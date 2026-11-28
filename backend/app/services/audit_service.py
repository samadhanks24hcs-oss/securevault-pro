"""The only place audit rows are created."""
import re

from sqlalchemy.orm import Session

from app.core.events import CATALOGUE, EventType
from app.models import AuditLog
from app.repositories import audit

_FORBIDDEN = ("password", "token", "secret", "hash", "cookie", "csrf", "session_token")  # belt and braces
_CTRL = re.compile(r"[\x00-\x1f\x7f]")
MAX_VALUE_LEN = 255


def _clean(key: str, value):
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, str):
        # Attacker-influenced text (paths, emails): strip control characters (log forging) and bound the length.
        return _CTRL.sub("", value)[:MAX_VALUE_LEN]
    raise TypeError(f"audit metadata '{key}' must be a string, number, boolean or null")


def record(db: Session, event: EventType, *, user_id: int | None = None, ip: str | None = None,
           metadata: dict | None = None) -> None:
    """Adds an audit row to the caller's transaction (committed together with the action it describes).
    Metadata keys must be declared for this event in the catalogue; anything else is a programming error."""
    metadata = metadata or {}
    allowed = CATALOGUE[event].metadata
    unknown = sorted(set(metadata) - allowed)
    if unknown:
        raise ValueError(f"{event.value}: metadata keys not in the catalogue: {unknown}")
    if any(f in k.lower() for k in metadata for f in _FORBIDDEN):
        raise ValueError("refusing to log secret-looking metadata keys")
    cleaned = {k: _clean(k, v) for k, v in metadata.items()}
    audit.add(db, AuditLog(user_id=user_id, event_type=event.value, ip_address=ip, event_metadata=cleaned))
