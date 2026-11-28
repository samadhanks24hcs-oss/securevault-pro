from datetime import datetime, timezone

from sqlalchemy import String, cast, func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, User


def add(db: Session, entry: AuditLog) -> None:
    db.add(entry)


def _aware(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=timezone.utc) if d is not None and d.tzinfo is None else d


def query(db: Session, *, event_types: list[str] | None = None, event_type: str | None = None,
          user_id: int | None = None, q: str | None = None, date_from: datetime | None = None,
          date_to: datetime | None = None, page: int = 1, page_size: int = 25):
    stmt = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.user_id)
    if event_types:
        stmt = stmt.where(AuditLog.event_type.in_(event_types))
    if event_type:
        stmt = stmt.where(AuditLog.event_type == event_type)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= _aware(date_from))
    if date_to:
        stmt = stmt.where(AuditLog.created_at <= _aware(date_to))
    if q:
        like = f"%{q.strip().lower().replace(chr(92), chr(92)*2).replace('%', chr(92)+'%').replace('_', chr(92)+'_')}%"
        stmt = stmt.where(func.lower(cast(AuditLog.event_metadata, String)).like(like, escape="\\") |
                          func.lower(User.email).like(like, escape="\\") |
                          func.lower(AuditLog.ip_address).like(like, escape="\\"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return rows, total


def recent_for_user(db: Session, user_id: int, event_type: str, limit: int = 10) -> list[AuditLog]:
    return list(db.scalars(select(AuditLog).where(AuditLog.user_id == user_id, AuditLog.event_type == event_type)
                           .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)))
