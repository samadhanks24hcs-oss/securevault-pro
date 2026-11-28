from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.events import EventType
from app.database.base import utcnow
from app.models import AccountStatus, LoginAttempt, PasswordResetToken, Role, User
from app.repositories import login_attempts, reset_tokens, sessions, users
from app.schemas.auth import RegisterRequest
from app.security import passwords
from app.security.tokens import generate_token, hash_token
from app.services import audit_service, email_simulator, session_service, throttle_service

INVALID_CREDENTIALS = ApiError(401, "INVALID_CREDENTIALS", "Invalid email or password.")


def _safe_identifier(email: str) -> str:
    """People sometimes paste a password into the email box; never persist non-email-looking input."""
    return email if "@" in email and len(email) <= 254 else "[invalid-identifier]"


def register(db: Session, data: RegisterRequest, ip: str) -> User:
    if users.get_by_email(db, data.email):
        raise ApiError(409, "EMAIL_EXISTS", "An account with this email already exists.")
    user = User(full_name=data.full_name, email=data.email, password_hash=passwords.hash_password(data.password),
                role=Role.USER.value, account_status=AccountStatus.ACTIVE.value,  # role is never client-supplied
                password_changed_at=utcnow())
    try:
        users.add(db, user)
        audit_service.record(db, EventType.USER_REGISTERED, user_id=user.id, ip=ip)
        db.commit()
    except IntegrityError:  # concurrent duplicate
        db.rollback()
        raise ApiError(409, "EMAIL_EXISTS", "An account with this email already exists.")
    return user


def login(db: Session, email: str, password: str, ip: str) -> tuple[User, str]:
    ident = _safe_identifier(email)
    throttle_service.enforce(db, ident, ip)

    user = users.get_by_email(db, email)
    if user is None:
        passwords.verify_dummy(password)  # equalise timing
        ok = False
    else:
        ok = passwords.verify_password(user.password_hash, password)

    if not ok:
        login_attempts.add(db, LoginAttempt(email_identifier=ident, ip_address=ip, success=False))
        audit_service.record(db, EventType.LOGIN_FAILED, user_id=user.id if user else None, ip=ip,
                             metadata={"email": ident})
        db.commit()
        raise INVALID_CREDENTIALS

    if user.account_status != AccountStatus.ACTIVE.value:  # only revealed after a correct password
        login_attempts.add(db, LoginAttempt(email_identifier=ident, ip_address=ip, success=False))
        audit_service.record(db, EventType.LOGIN_FAILED, user_id=user.id, ip=ip,
                             metadata={"email": ident, "reason": "ACCOUNT_SUSPENDED"})
        db.commit()
        raise ApiError(403, "ACCOUNT_SUSPENDED", "This account is suspended. Contact an administrator.")

    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(password)
    user.last_login = utcnow()
    raw = session_service.create(db, user)  # fresh identifier on every login (no fixation)
    login_attempts.add(db, LoginAttempt(email_identifier=ident, ip_address=ip, success=True))
    audit_service.record(db, EventType.LOGIN_SUCCESS, user_id=user.id, ip=ip)
    db.commit()
    return user, raw


def logout(db: Session, sess, ip: str) -> None:
    session_service.revoke(db, sess)
    audit_service.record(db, EventType.LOGOUT, user_id=sess.user_id, ip=ip)
    db.commit()


def request_password_reset(db: Session, email: str, ip: str) -> None:
    """Caller always returns the same response whether or not the account exists."""
    s = get_settings()
    user = users.get_by_email(db, email)
    if user is None or user.account_status != AccountStatus.ACTIVE.value:
        return
    now = utcnow()
    if reset_tokens.count_since(db, user.id, now - timedelta(hours=1)) >= s.max_reset_tokens_per_hour:
        return  # silently rate-limited (prevents email flooding)
    reset_tokens.invalidate_unused_for_user(db, user.id, now)
    raw = generate_token()
    reset_tokens.add(db, PasswordResetToken(user_id=user.id, token_hash=hash_token(raw), created_at=now,
                                            expires_at=now + timedelta(minutes=s.reset_token_ttl_minutes)))
    audit_service.record(db, EventType.PASSWORD_RESET_REQUESTED, user_id=user.id, ip=ip)
    db.commit()
    email_simulator.send_reset_link(user.email, f"{s.frontend_url}/reset-password?token={raw}")


def reset_password(db: Session, raw_token: str, new_password: str, ip: str) -> None:
    bad = ApiError(400, "INVALID_RESET_TOKEN", "This reset link is invalid or has expired.")
    now = utcnow()
    tok = reset_tokens.get_by_hash(db, hash_token(raw_token))
    if tok is None or tok.used_at is not None or tok.expires_at <= now:
        raise bad
    user = users.get_by_id(db, tok.user_id)
    if user is None or user.account_status != AccountStatus.ACTIVE.value:
        raise bad
    if not reset_tokens.consume(db, tok.id, now):  # lost a race: someone else used it
        db.rollback()
        raise bad
    user.password_hash = passwords.hash_password(new_password)
    user.password_changed_at = now
    reset_tokens.invalidate_unused_for_user(db, user.id, now)
    revoked = sessions.revoke_all_for_user(db, user.id, now)  # old sessions must not survive a reset
    audit_service.record(db, EventType.PASSWORD_RESET_COMPLETED, user_id=user.id, ip=ip,
                         metadata={"sessions_revoked": revoked})
    db.commit()
