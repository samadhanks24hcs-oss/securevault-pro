from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.base import utcnow
from app.models import AccountStatus, User, UserSession
from app.repositories import sessions
from app.security.tokens import generate_token, hash_token


def create(db: Session, user: User) -> str:
    """Returns the raw token (sent to the browser once). Only its hash is stored."""
    s = get_settings()
    now = utcnow()
    raw = generate_token()
    sessions.add(db, UserSession(user_id=user.id, session_token_hash=hash_token(raw), created_at=now,
                                 last_activity=now, expires_at=now + timedelta(minutes=s.session_ttl_minutes)))
    return raw


def _hard_limit(sess: UserSession):
    return sess.created_at + timedelta(hours=get_settings().session_absolute_max_hours)


def validate(db: Session, raw: str) -> tuple[UserSession, User] | None:
    s = get_settings()
    now = utcnow()
    sess = sessions.get_by_hash(db, hash_token(raw))
    if sess is None or sess.revoked_at is not None or sess.expires_at <= now or now >= _hard_limit(sess):
        return None
    sess.last_activity = now
    sess.expires_at = min(now + timedelta(minutes=s.session_ttl_minutes), _hard_limit(sess))  # sliding, capped
    db.commit()
    return sess, sess.user


def rotate(db: Session, old: UserSession) -> str:
    """Privilege-changing event (e.g. password change): issue a new identifier, kill the old one.
    created_at is carried over so rotation cannot be used to extend the absolute lifetime."""
    s = get_settings()
    now = utcnow()
    raw = generate_token()
    sessions.add(db, UserSession(user_id=old.user_id, session_token_hash=hash_token(raw), created_at=old.created_at,
                                 last_activity=now,
                                 expires_at=min(now + timedelta(minutes=s.session_ttl_minutes), _hard_limit(old))))
    old.revoked_at = now
    return raw


def revoke(db: Session, sess: UserSession) -> None:
    if sess.revoked_at is None:
        sess.revoked_at = utcnow()


def list_active(db: Session, user_id: int) -> list[UserSession]:
    now = utcnow()
    return [x for x in sessions.list_active(db, user_id, now) if now < _hard_limit(x)]


def is_user_active(user: User) -> bool:
    return user.account_status == AccountStatus.ACTIVE.value
