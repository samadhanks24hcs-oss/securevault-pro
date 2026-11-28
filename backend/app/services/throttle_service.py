"""Progressive login throttling.
After N failures inside the window, further attempts are refused for base*2^k seconds (capped).
Throttled requests are NOT recorded as failures, so an attacker cannot extend a victim's delay
indefinitely by hammering; the cap bounds the worst-case denial of service to throttle_max_seconds.
A successful login resets the per-email counter (the attacker cannot succeed without the password)."""
import math
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.database.base import utcnow
from app.repositories import login_attempts


def _retry_after(failures: list[datetime], threshold: int, now: datetime) -> int:
    s = get_settings()
    n = len(failures)
    if n < threshold:
        return 0
    delay = min(s.throttle_base_seconds * 2 ** min(n - threshold, 10), s.throttle_max_seconds)
    remaining = (failures[-1] + timedelta(seconds=delay) - now).total_seconds()
    return max(0, math.ceil(remaining))


def enforce(db: Session, email: str, ip: str) -> None:
    s = get_settings()
    now = utcnow()
    since = now - timedelta(minutes=s.throttle_window_minutes)
    ok = login_attempts.last_success(db, email)
    email_since = max(since, ok) if ok else since
    wait = max(
        _retry_after(login_attempts.failure_times(db, email_since, email=email), s.login_fail_threshold, now),
        _retry_after(login_attempts.failure_times(db, since, ip=ip), s.login_ip_fail_threshold, now),
    )
    if wait > 0:
        raise ApiError(429, "TOO_MANY_ATTEMPTS", "Too many failed attempts. Please try again later.",
                       headers={"Retry-After": str(wait)})
