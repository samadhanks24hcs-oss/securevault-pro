"""Security event catalogue: the single source of truth for what can be recorded.

Each event declares a description, a severity, whether it surfaces on the security-monitoring view, and the
exact metadata keys it may carry. The recorder rejects anything else, so a new field (or a secret) cannot reach
the audit log by accident. docs/event-catalogue.md is generated from this file and a test keeps them in sync."""
import enum
from dataclasses import dataclass


class EventType(str, enum.Enum):
    USER_REGISTERED = "USER_REGISTERED"
    LOGIN_SUCCESS = "LOGIN_SUCCESS"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"  # nosec B105
    PASSWORD_RESET_REQUESTED = "PASSWORD_RESET_REQUESTED"  # nosec B105
    PASSWORD_RESET_COMPLETED = "PASSWORD_RESET_COMPLETED"  # nosec B105
    SESSION_REVOKED = "SESSION_REVOKED"
    ACCOUNT_SUSPENDED = "ACCOUNT_SUSPENDED"
    ACCOUNT_REACTIVATED = "ACCOUNT_REACTIVATED"
    ROLE_CHANGED = "ROLE_CHANGED"
    UNAUTHORIZED_ACCESS_ATTEMPT = "UNAUTHORIZED_ACCESS_ATTEMPT"
    AUDIT_EXPORTED = "AUDIT_EXPORTED"


@dataclass(frozen=True)
class EventSpec:
    description: str
    severity: str            # info | notice | warning | critical
    security_relevant: bool  # shown on the admin security-monitoring view
    metadata: frozenset[str]  # the only keys allowed in this event's metadata
    actor: str               # what the audit row's user_id means for this event


def _s(description, severity, relevant, keys, actor="The user the event is about"):
    return EventSpec(description, severity, relevant, frozenset(keys), actor)


_ADMIN = "The administrator who performed the action"

CATALOGUE: dict[EventType, EventSpec] = {
    EventType.USER_REGISTERED: _s("A new account was created (public registration or the admin bootstrap command).",
                                  "info", False, ["role", "via"]),
    EventType.LOGIN_SUCCESS: _s("A user signed in and a new session was created.", "info", False, []),
    EventType.LOGIN_FAILED: _s("A sign-in (or a password re-check) failed: wrong credentials, or a suspended account.",
                               "warning", True, ["email", "reason"], "The matching account, if the email exists"),
    EventType.LOGOUT: _s("A user signed out and the session was revoked.", "info", False, []),
    EventType.PASSWORD_CHANGED: _s("A signed-in user changed their password. Other sessions were revoked.",
                                   "notice", True, ["other_sessions_revoked"]),
    EventType.PASSWORD_RESET_REQUESTED: _s("A password-reset link was generated for an existing account.",
                                           "notice", True, []),
    EventType.PASSWORD_RESET_COMPLETED: _s("A password was reset with a valid token. All sessions were revoked.",
                                           "notice", True, ["sessions_revoked"]),
    EventType.SESSION_REVOKED: _s("One or more sessions were ended by their owner or by an administrator.",
                                  "notice", True, ["session_id", "count", "scope", "by", "target_user_id"],
                                  "The user (or administrator) who revoked the session(s)"),
    EventType.ACCOUNT_SUSPENDED: _s("An administrator suspended an account. Its sessions were revoked.",
                                    "warning", True, ["target_user_id", "reason", "sessions_revoked"], _ADMIN),
    EventType.ACCOUNT_REACTIVATED: _s("An administrator reactivated a suspended account.",
                                      "notice", True, ["target_user_id", "reason"], _ADMIN),
    EventType.ROLE_CHANGED: _s("An administrator changed a user's role. The target's sessions were revoked.",
                               "warning", True, ["target_user_id", "from", "to", "sessions_revoked"], _ADMIN),
    EventType.UNAUTHORIZED_ACCESS_ATTEMPT: _s("A signed-in user requested something their role does not permit.",
                                              "critical", True, ["method", "path", "required", "role"],
                                              "The user who made the forbidden request"),
    EventType.AUDIT_EXPORTED: _s("An administrator exported audit-log records.", "notice", True,
                                 ["format", "rows", "truncated"], _ADMIN),
}

if set(CATALOGUE) != set(EventType):  # explicit check (asserts vanish under python -O)
    raise RuntimeError("every event type needs a catalogue entry")

SECURITY_EVENT_TYPES = [e for e, spec in CATALOGUE.items() if spec.security_relevant]
