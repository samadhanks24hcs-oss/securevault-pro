from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import PasswordResetToken


def add(db: Session, t: PasswordResetToken) -> PasswordResetToken:
    db.add(t)
    db.flush()
    return t


def get_by_hash(db: Session, token_hash: str) -> PasswordResetToken | None:
    return db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash))


def invalidate_unused_for_user(db: Session, user_id: int, now: datetime) -> None:
    db.execute(update(PasswordResetToken)
               .where(PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None))
               .values(used_at=now))


def consume(db: Session, token_id: int, now: datetime) -> bool:
    """Atomic single-use: only one concurrent caller can flip used_at from NULL."""
    res = db.execute(update(PasswordResetToken)
                     .where(PasswordResetToken.id == token_id, PasswordResetToken.used_at.is_(None))
                     .values(used_at=now))
    return res.rowcount == 1


def count_since(db: Session, user_id: int, since: datetime) -> int:
    return db.scalar(select(func.count()).select_from(PasswordResetToken)
                     .where(PasswordResetToken.user_id == user_id, PasswordResetToken.created_at >= since)) or 0
