from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import LoginAttempt


def add(db: Session, a: LoginAttempt) -> None:
    db.add(a)


def failure_times(db: Session, since: datetime, *, email: str | None = None, ip: str | None = None) -> list[datetime]:
    q = select(LoginAttempt.created_at).where(LoginAttempt.success.is_(False), LoginAttempt.created_at >= since)
    if email is not None:
        q = q.where(LoginAttempt.email_identifier == email)
    if ip is not None:
        q = q.where(LoginAttempt.ip_address == ip)
    return list(db.scalars(q.order_by(LoginAttempt.created_at)))


def last_success(db: Session, email: str) -> datetime | None:
    return db.scalar(select(func.max(LoginAttempt.created_at))
                     .where(LoginAttempt.email_identifier == email, LoginAttempt.success.is_(True)))
