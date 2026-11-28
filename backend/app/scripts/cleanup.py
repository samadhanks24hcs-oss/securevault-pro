"""Data minimisation: delete short-lived security data once it has no further use.
Usage (from backend/, e.g. daily from Task Scheduler/cron):  python -m app.scripts.cleanup

Removes expired/revoked sessions, spent or expired reset tokens and old login attempts, after the retention
windows in settings. audit_logs are NEVER touched (they are append-only)."""
from datetime import datetime, timedelta

from sqlalchemy import delete, or_
from sqlalchemy.orm import Session

from app.database.base import utcnow
from app.models import LoginAttempt, PasswordResetToken, UserSession


def purge_expired(db: Session, now: datetime | None = None, *, session_days: int = 7, reset_days: int = 1,
                  attempt_days: int = 35) -> dict[str, int]:
    now = now or utcnow()
    s_cut, r_cut, a_cut = (now - timedelta(days=d) for d in (session_days, reset_days, attempt_days))
    sessions = db.execute(delete(UserSession).where(or_(UserSession.expires_at < s_cut, UserSession.revoked_at < s_cut))).rowcount
    tokens = db.execute(delete(PasswordResetToken).where(
        or_(PasswordResetToken.expires_at < r_cut, PasswordResetToken.used_at < r_cut))).rowcount
    attempts = db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < a_cut)).rowcount
    db.commit()
    return {"sessions": sessions, "reset_tokens": tokens, "login_attempts": attempts}


def main() -> None:
    from app.core.config import get_settings
    from app.database.session import SessionLocal
    s = get_settings()
    with SessionLocal() as db:
        r = purge_expired(db, session_days=s.retention_sessions_days, reset_days=s.retention_reset_tokens_days,
                          attempt_days=s.retention_login_attempts_days)
    print("Removed:", ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in r.items()))


if __name__ == "__main__":
    main()
