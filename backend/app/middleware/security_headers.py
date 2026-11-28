"""Security headers + request correlation id on every response (pure ASGI, so it also covers error responses)."""
import re
import uuid

from starlette.datastructures import Headers, MutableHeaders

_ID_OK = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
DOC_PATHS = ("/docs", "/redoc", "/openapi.json")  # Swagger UI needs inline scripts; these are off in production


def headers_for(path: str, hsts: bool) -> dict[str, str]:
    h = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    if not path.startswith(DOC_PATHS):
        # The API returns JSON only, so nothing may load, frame or submit from it.
        h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    if hsts:
        h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    return h


def new_request_id(incoming: str | None) -> str:
    return incoming if incoming and _ID_OK.fullmatch(incoming) else uuid.uuid4().hex


class SecurityHeadersMiddleware:
    def __init__(self, app, hsts: bool = False):
        self.app, self.hsts = app, hsts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        rid = new_request_id(Headers(scope=scope).get("x-request-id"))
        scope.setdefault("state", {})["request_id"] = rid
        path = scope["path"]

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                for k, v in headers_for(path, self.hsts).items():
                    h[k] = v
                if path.startswith("/api/"):
                    h.setdefault("Cache-Control", "no-store")  # account data must never sit in a shared cache
                h["X-Request-ID"] = rid
            await send(message)

        await self.app(scope, receive, send_with_headers)
