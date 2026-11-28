from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import UserSession


def add(db: Session, s: UserSession) -> UserSession:
    db.add(s)
    db.flush()
    return s


def get_by_hash(db: Session, token_hash: str) -> UserSession | None:
    return db.scalar(select(UserSession).where(UserSession.session_token_hash == token_hash))


def get_for_user(db: Session, user_id: int, session_id: int) -> UserSession | None:
    """Ownership is part of the query itself (IDOR protection)."""
    return db.scalar(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user_id))


def list_active(db: Session, user_id: int, now: datetime) -> list[UserSession]:
    return list(db.scalars(select(UserSession).where(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None), UserSession.expires_at > now,
    ).order_by(UserSession.created_at.desc())))


def revoke_all_for_user(db: Session, user_id: int, now: datetime) -> int:
    res = db.execute(update(UserSession)
                     .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
                     .values(revoked_at=now))
    return res.rowcount


def revoke_others(db: Session, user_id: int, keep_id: int, now: datetime) -> int:
    res = db.execute(update(UserSession)
                     .where(UserSession.user_id == user_id, UserSession.id != keep_id,
                            UserSession.revoked_at.is_(None), UserSession.expires_at > now)
                     .values(revoked_at=now))
    return res.rowcount
