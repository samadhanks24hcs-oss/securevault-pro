from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.deps import SESSION_COOKIE
from app.core.config import get_settings
from app.security.csrf import verify_token

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# Pre-authentication endpoints: no session to ride, so no token (Origin is still checked).
TOKEN_EXEMPT = {"/api/v1/auth/login", "/api/v1/auth/register",
                "/api/v1/auth/forgot-password", "/api/v1/auth/reset-password"}


def _deny(code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=403)


class CSRFMiddleware(BaseHTTPMiddleware):
    """Deny-by-default for every state-changing /api request (new routes are covered automatically)."""

    async def dispatch(self, request, call_next):
        if request.method in SAFE_METHODS or not request.url.path.startswith("/api/"):
            return await call_next(request)
        origin = request.headers.get("origin")
        if origin is not None and origin not in get_settings().cors_origin_list:
            return _deny("CSRF_ORIGIN", "Cross-site request blocked.")
        cookie = request.cookies.get(SESSION_COOKIE)
        if cookie and request.url.path not in TOKEN_EXEMPT:
            if not verify_token(cookie, request.headers.get("x-csrf-token", "")):
                return _deny("CSRF_FAILED", "Missing or invalid CSRF token.")
        return await call_next(request)
