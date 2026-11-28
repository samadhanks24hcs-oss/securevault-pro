from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.events import SECURITY_EVENT_TYPES
from app.models import AuditLog, LoginAttempt, User, UserSession


def _count(db: Session, stmt) -> int:
    return db.scalar(stmt) or 0


def overview(db: Session, now: datetime) -> dict:
    day, week = now - timedelta(hours=24), now - timedelta(days=7)
    users = select(func.count()).select_from(User)
    return {
        "total_users": _count(db, users),
        "active_accounts": _count(db, users.where(User.account_status == "ACTIVE")),
        "suspended_accounts": _count(db, users.where(User.account_status == "SUSPENDED")),
        "administrators": _count(db, users.where(User.role == "ADMIN")),
        "recent_registrations_7d": _count(db, users.where(User.created_at >= week)),
        "failed_logins_24h": _count(db, select(func.count()).select_from(LoginAttempt)
                                    .where(LoginAttempt.success.is_(False), LoginAttempt.created_at >= day)),
        "active_sessions": _count(db, select(func.count()).select_from(UserSession)
                                  .where(UserSession.revoked_at.is_(None), UserSession.expires_at > now)),
        "security_events_24h": _count(db, select(func.count()).select_from(AuditLog).where(
            AuditLog.event_type.in_([e.value for e in SECURITY_EVENT_TYPES]), AuditLog.created_at >= day)),
    }


def repeated_failures(db: Session, now: datetime, minimum: int = 3, limit: int = 20):
    cnt = func.count()
    return db.execute(select(LoginAttempt.email_identifier, cnt, func.max(LoginAttempt.created_at))
                      .where(LoginAttempt.success.is_(False), LoginAttempt.created_at >= now - timedelta(hours=24))
                      .group_by(LoginAttempt.email_identifier).having(cnt >= minimum)
                      .order_by(cnt.desc()).limit(limit)).all()


def user_extras(db: Session, user: User, now: datetime) -> tuple[int, int]:
    sessions = _count(db, select(func.count()).select_from(UserSession).where(
        UserSession.user_id == user.id, UserSession.revoked_at.is_(None), UserSession.expires_at > now))
    failed = _count(db, select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.email_identifier == user.email, LoginAttempt.success.is_(False),
        LoginAttempt.created_at >= now - timedelta(hours=24)))
    return sessions, failed


def daily_series(db: Session, now: datetime, days: int) -> list[dict]:
    """Per-day counts for the last `days` days (UTC), zero-filled. Bucketed in Python so it behaves the same
    on SQLite and PostgreSQL; fine at this scale, use SQL date_trunc for very large tables."""
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    buckets = {(start + timedelta(days=i)).date().isoformat():
               {"date": (start + timedelta(days=i)).date().isoformat(), "successful_logins": 0,
                "failed_logins": 0, "registrations": 0} for i in range(days)}
    for created, ok in db.execute(select(LoginAttempt.created_at, LoginAttempt.success)
                                  .where(LoginAttempt.created_at >= start)):
        b = buckets.get(created.date().isoformat())
        if b:
            b["successful_logins" if ok else "failed_logins"] += 1
    for (created,) in db.execute(select(User.created_at).where(User.created_at >= start)):
        b = buckets.get(created.date().isoformat())
        if b:
            b["registrations"] += 1
    return list(buckets.values())


def event_breakdown(db: Session, now: datetime, days: int) -> list[tuple[str, int]]:
    cnt = func.count()
    return [(t, c) for t, c in db.execute(
        select(AuditLog.event_type, cnt).where(AuditLog.created_at >= now - timedelta(days=days))
        .group_by(AuditLog.event_type).order_by(cnt.desc(), AuditLog.event_type))]
