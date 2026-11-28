"""Request-size and content-type limits for the JSON API (pure ASGI, runs before the body is read)."""
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

BODY_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


class RequestLimitsMiddleware:
    """Servers enforce Content-Length against the actual bytes, so checking the declared length is a real limit.
    Chunked uploads (no declared length) are refused rather than counted."""

    def __init__(self, app, max_body: int):
        self.app, self.max_body = app, max_body

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in BODY_METHODS or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        h = Headers(scope=scope)
        length, chunked = h.get("content-length"), "chunked" in h.get("transfer-encoding", "").lower()
        resp = None
        if chunked:
            resp = _err(411, "LENGTH_REQUIRED", "Chunked request bodies are not accepted.")
        elif length is not None:
            if not length.isdigit():
                resp = _err(400, "BAD_REQUEST", "Invalid Content-Length.")
            elif int(length) > self.max_body:
                resp = _err(413, "PAYLOAD_TOO_LARGE", "Request body is too large.")
            elif int(length) > 0 and not h.get("content-type", "").lower().startswith("application/json"):
                resp = _err(415, "UNSUPPORTED_MEDIA_TYPE", "Content-Type must be application/json.")
        if resp is not None:
            return await resp(scope, receive, send)
        await self.app(scope, receive, send)
