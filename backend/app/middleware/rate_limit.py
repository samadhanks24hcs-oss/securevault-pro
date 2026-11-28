"""Per-IP sliding-window rate limits (in addition to the per-account login throttling).

In-memory and per process: correct for one worker. With several workers/instances, each keeps its own counters,
so move this to a shared store (e.g. Redis) before scaling out. Behind a reverse proxy the client address is the
proxy unless uvicorn is started with --proxy-headers and --forwarded-allow-ips set to that proxy only."""
import math
import threading
import time
from collections import deque

from fastapi.responses import JSONResponse

from app.core.config import get_settings

MAX_KEYS = 50_000


class SlidingWindowLimiter:
    def __init__(self):
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def hit(self, key: str, limit: int, window: float, now: float | None = None) -> int:
        """Records a request. Returns 0 if allowed, otherwise the seconds until a slot frees up."""
        now = time.monotonic() if now is None else now
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                return max(1, math.ceil(q[0] + window - now))
            q.append(now)
            if len(self._hits) > MAX_KEYS:  # bound memory under address-spraying
                for k in [k for k, v in self._hits.items() if not v or v[-1] <= now - window][:MAX_KEYS // 2]:
                    self._hits.pop(k, None)
            return 0


limiter = SlidingWindowLimiter()


def _rules(method: str, path: str) -> list[tuple[str, int, float]]:
    s = get_settings()
    rules = [("global", s.rate_limit_global_per_minute, 60.0)]
    if method == "POST":
        per_hour = {"/api/v1/auth/register": s.rate_limit_register_per_hour,
                    "/api/v1/auth/forgot-password": s.rate_limit_forgot_per_hour,
                    "/api/v1/auth/reset-password": s.rate_limit_reset_per_hour}.get(path)
        if per_hour is not None:
            rules.append((path, per_hour, 3600.0))
    return rules


class RateLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/") or not get_settings().rate_limit_enabled:
            return await self.app(scope, receive, send)
        ip = scope["client"][0] if scope.get("client") else "unknown"
        for name, limit, window in _rules(scope["method"], scope["path"]):
            wait = limiter.hit(f"{ip}|{name}", limit, window)
            if wait:
                resp = JSONResponse({"error": {"code": "RATE_LIMITED", "message": "Too many requests. Please slow down."}},
                                    status_code=429, headers={"Retry-After": str(wait)})
                return await resp(scope, receive, send)
        await self.app(scope, receive, send)
