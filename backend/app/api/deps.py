from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.events import EventType
from app.database.session import get_db
from app.models import User, UserSession
from app.security.permissions import Permission, has_permission
from app.services import audit_service, session_service

SESSION_COOKIE = "sv_session"


def client_ip(request: Request) -> str:
    # Deliberately ignores X-Forwarded-For (spoofable). Behind a trusted proxy, configure the
    # server's proxy-headers support instead.
    return request.client.host if request.client else "unknown"


def get_current_session(request: Request, db: Session = Depends(get_db)) -> tuple[UserSession, User]:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        raise ApiError(401, "NOT_AUTHENTICATED", "Authentication required.")
    found = session_service.validate(db, raw)
    if found is None:
        raise ApiError(401, "SESSION_EXPIRED", "Your session has expired. Please sign in again.")
    if not session_service.is_user_active(found[1]):
        raise ApiError(403, "ACCOUNT_SUSPENDED", "This account is suspended.")
    return found


def get_current_user(current: tuple[UserSession, User] = Depends(get_current_session)) -> User:
    return current[1]


COOKIE_PATH = "/api"


def set_session_cookie(response: Response, raw: str) -> None:
    s = get_settings()
    response.set_cookie(SESSION_COOKIE, raw, max_age=s.session_ttl_minutes * 60, httponly=True,
                        secure=s.is_production, samesite="lax", path=COOKIE_PATH)


def require_permission(permission: Permission):
    """Authorization dependency. The role is read from the database on every request (never cached in
    the session), so demotions take effect immediately. Authenticated-but-forbidden attempts are audited."""

    def dependency(request: Request, current=Depends(get_current_session), db: Session = Depends(get_db)):
        _, user = current
        if not has_permission(user.role, permission):
            audit_service.record(db, EventType.UNAUTHORIZED_ACCESS_ATTEMPT, user_id=user.id, ip=client_ip(request),
                                 metadata={"method": request.method, "path": request.url.path,
                                           "required": permission.value, "role": user.role})
            db.commit()
            raise ApiError(403, "FORBIDDEN", "You do not have permission to perform this action.")
        return current

    return dependency
