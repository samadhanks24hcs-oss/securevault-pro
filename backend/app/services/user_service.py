from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.events import EventType
from app.database.base import utcnow
from app.models import LoginAttempt, User, UserSession
from app.repositories import login_attempts, sessions
from app.security import passwords
from app.services import audit_service, session_service, throttle_service


def change_password(db: Session, sess: UserSession, user: User, current: str, new: str, ip: str) -> str:
    """Returns the raw token of the rotated session."""
    # Same throttle as login: a stolen session must not allow unlimited guessing of the current password.
    throttle_service.enforce(db, user.email, ip)
    if not passwords.verify_password(user.password_hash, current):
        login_attempts.add(db, LoginAttempt(email_identifier=user.email, ip_address=ip, success=False))
        audit_service.record(db, EventType.LOGIN_FAILED, user_id=user.id, ip=ip,
                             metadata={"reason": "PASSWORD_CHANGE_VERIFICATION"})
        db.commit()
        raise ApiError(400, "INVALID_CURRENT_PASSWORD", "Current password is incorrect.")
    problems = passwords.validate_password_policy(new, email=user.email, full_name=user.full_name)
    if passwords.verify_password(user.password_hash, new):
        problems.append("Must differ from your current password.")
    if problems:
        raise ApiError(422, "VALIDATION_ERROR", " ".join(problems))
    now = utcnow()
    user.password_hash = passwords.hash_password(new)
    user.password_changed_at = now
    revoked = sessions.revoke_others(db, user.id, sess.id, now)  # other devices are signed out
    raw = session_service.rotate(db, sess)                        # and this one gets a new identifier
    audit_service.record(db, EventType.PASSWORD_CHANGED, user_id=user.id, ip=ip,
                         metadata={"other_sessions_revoked": revoked})
    db.commit()
    return raw


def revoke_session(db: Session, current: UserSession, user: User, session_id: int, ip: str) -> None:
    target = sessions.get_for_user(db, user.id, session_id)
    if target is None:  # also covers other users' sessions: 404, not 403, to avoid enumeration
        raise ApiError(404, "NOT_FOUND", "Session not found.")
    if target.id == current.id:
        raise ApiError(400, "CANNOT_REVOKE_CURRENT", "Use sign out to end your current session.")
    session_service.revoke(db, target)
    audit_service.record(db, EventType.SESSION_REVOKED, user_id=user.id, ip=ip,
                         metadata={"session_id": target.id, "scope": "single", "by": "self"})
    db.commit()


def revoke_other_sessions(db: Session, current: UserSession, user: User, ip: str) -> int:
    n = sessions.revoke_others(db, user.id, current.id, utcnow())
    audit_service.record(db, EventType.SESSION_REVOKED, user_id=user.id, ip=ip,
                         metadata={"count": n, "scope": "others", "by": "self"})
    db.commit()
    return n
