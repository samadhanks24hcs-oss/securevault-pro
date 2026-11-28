"""Consistent error format: {"error": {"code", "message", "details"?}}.
Validation errors never echo submitted values (they could contain passwords)."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("securevault")


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, headers: dict | None = None):
        self.status_code, self.code, self.message, self.headers = status_code, code, message, headers


def _resp(status: int, code: str, message: str, details=None, headers=None) -> JSONResponse:
    body: dict = {"error": {"code": code, "message": message}}
    if details:
        body["error"]["details"] = details
    return JSONResponse(body, status_code=status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(_: Request, exc: ApiError):
        return _resp(exc.status_code, exc.code, exc.message, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(p) for p in e["loc"][1:]) or "body",
             "message": str(e["msg"]).removeprefix("Value error, ")}
            for e in exc.errors()
        ]
        return _resp(422, "VALIDATION_ERROR", "Request validation failed.", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        codes = {401: "NOT_AUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}
        return _resp(exc.status_code, codes.get(exc.status_code, "HTTP_ERROR"), str(exc.detail))

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        rid = request.scope.get("state", {}).get("request_id", "-")
        log.error("Unhandled error [request_id=%s]", rid, exc_info=exc)  # details stay server-side
        # This response is produced outside the normal middleware stack, so add the protective headers here.
        from app.core.config import get_settings
        from app.middleware.security_headers import headers_for
        headers = {**headers_for(request.url.path, get_settings().is_production), "X-Request-ID": rid,
                   "Cache-Control": "no-store"}
        r = _resp(500, "INTERNAL_ERROR", "An unexpected error occurred.", headers=headers)
        import json
        r.body = json.dumps({"error": {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred.",
                                       "reference": rid}}).encode()
        r.headers["content-length"] = str(len(r.body))
        return r
