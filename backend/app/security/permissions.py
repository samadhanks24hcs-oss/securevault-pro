"""Role -> permission map. Routes ask for a *permission*, never for a role, so new roles
(e.g. AUDITOR) are added here without touching any route. Unknown roles get nothing (deny by default)."""
import enum


class Permission(str, enum.Enum):
    PROFILE_READ = "profile:read"
    PROFILE_UPDATE = "profile:update"
    PASSWORD_CHANGE = "password:change"  # nosec B105
    SESSIONS_MANAGE_OWN = "sessions:manage_own"
    ACTIVITY_READ_OWN = "activity:read_own"
    ADMIN_DASHBOARD = "admin:dashboard"
    USERS_READ = "users:read"
    USERS_UPDATE_ROLE = "users:update_role"
    USERS_UPDATE_STATUS = "users:update_status"
    USERS_REVOKE_SESSIONS = "users:revoke_sessions"
    AUDIT_READ = "audit:read"
    AUDIT_EXPORT = "audit:export"


_USER = frozenset({Permission.PROFILE_READ, Permission.PROFILE_UPDATE, Permission.PASSWORD_CHANGE,
                   Permission.SESSIONS_MANAGE_OWN, Permission.ACTIVITY_READ_OWN})
_ADMIN = _USER | frozenset({Permission.ADMIN_DASHBOARD, Permission.USERS_READ, Permission.USERS_UPDATE_ROLE,
                            Permission.USERS_UPDATE_STATUS, Permission.USERS_REVOKE_SESSIONS,
                            Permission.AUDIT_READ, Permission.AUDIT_EXPORT})

ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {"USER": _USER, "ADMIN": _ADMIN}


def has_permission(role: str, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
