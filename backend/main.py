from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.middleware.csrf import CSRFMiddleware
from app.middleware.limits import RequestLimitsMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or get_settings()
    docs = s.docs_enabled  # API documentation is not published in production
    app = FastAPI(title="SecureVault Pro API", version="0.9.0", docs_url="/docs" if docs else None,
                  redoc_url="/redoc" if docs else None, openapi_url="/openapi.json" if docs else None)
    register_error_handlers(app)
    app.include_router(api_router)

    # add_middleware: the LAST one added is the OUTERMOST. Request flow, outside -> in:
    #   security headers -> host check -> CORS -> rate limit -> size/type limits -> CSRF -> routes
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(RequestLimitsMiddleware, max_body=s.max_body_bytes)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"],  # strict allowlist (no wildcard with credentials)
                       allow_headers=["Content-Type", "X-CSRF-Token"],
                       expose_headers=["Content-Disposition", "X-Export-Rows", "X-Export-Truncated", "Retry-After",
                                       "X-Request-ID"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=s.allowed_host_list)
    app.add_middleware(SecurityHeadersMiddleware, hsts=s.is_production)

    @app.get("/health", tags=["system"])
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
