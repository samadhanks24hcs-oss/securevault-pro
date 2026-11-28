import json
import logging
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings, get_settings
from app.database.base import utcnow
from app.middleware.rate_limit import SlidingWindowLimiter
from app.models import AuditLog, LoginAttempt, PasswordResetToken, User, UserSession
from app.scripts.cleanup import purge_expired
from main import create_app
from tests.conftest import PW, login, register

B = "/api/v1"
PROD = dict(app_env="production", secret_key="k" * 48, cors_origins="https://app.example.com",
            frontend_url="https://app.example.com", allowed_hosts="api.example.com")


# ---------- security headers ----------
EXPECTED = {"x-content-type-options": "nosniff", "x-frame-options": "DENY", "referrer-policy": "no-referrer",
            "cross-origin-opener-policy": "same-origin", "cross-origin-resource-policy": "same-origin"}


def assert_hardened(r):
    for k, v in EXPECTED.items():
        assert r.headers[k] == v, k
    csp = r.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
    assert "camera=()" in r.headers["permissions-policy"]


def test_headers_on_success_error_validation_and_unauthenticated_responses(client):
    for r in (client.get("/health"), client.get(f"{B}/auth/session"), client.post(f"{B}/auth/login", json={"email": "x"}),
              client.get(f"{B}/does-not-exist"), client.post(f"{B}/auth/login", json={"email": "a@b.co", "password": "x"})):
        assert_hardened(r)


def test_api_responses_are_never_cacheable_and_have_no_hsts_in_development(client):
    r = client.get(f"{B}/auth/session")
    assert r.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in r.headers


def test_hsts_and_no_docs_in_production():
    app = create_app(Settings(**PROD))
    c = TestClient(app, base_url="https://api.example.com")
    r = c.get("/health")
    assert r.headers["strict-transport-security"] == "max-age=63072000; includeSubDomains"
    assert_hardened(r)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404


def test_docs_available_in_development(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_headers_survive_cors_preflight_and_rate_limit_responses(client, monkeypatch):
    pre = client.options(f"{B}/auth/login", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert pre.headers["x-content-type-options"] == "nosniff"
    monkeypatch.setattr(get_settings(), "rate_limit_global_per_minute", 1)
    client.get("/health"); client.get(f"{B}/auth/session")
    r = client.get(f"{B}/auth/session", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 429 and r.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert_hardened(r)


def test_untrusted_host_header_is_rejected(client):
    assert client.get("/health", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/health").status_code == 200


# ---------- request ids and safe errors ----------
def test_request_id_is_issued_echoed_or_replaced(client):
    assert len(client.get("/health").headers["x-request-id"]) == 32
    assert client.get("/health", headers={"X-Request-ID": "trace-1234-abcd"}).headers["x-request-id"] == "trace-1234-abcd"
    bad = client.get("/health", headers={"X-Request-ID": "x\"><script>"}).headers["x-request-id"]
    assert bad != 'x"><script>' and len(bad) == 32


def test_unhandled_errors_leak_nothing_but_carry_a_reference(caplog):
    app = create_app()

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internal detail: password=hunter2 at /srv/app.py")

    c = TestClient(app, raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="securevault"):
        r = c.get("/boom", headers={"X-Request-ID": "trace-9999-zzzz"})
    assert r.status_code == 500
    body = r.json()["error"]
    assert body == {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred.", "reference": "trace-9999-zzzz"}
    assert "hunter2" not in r.text and "Traceback" not in r.text and "app.py" not in r.text
    assert r.headers["x-request-id"] == "trace-9999-zzzz"
    assert_hardened(r)
    assert any("trace-9999-zzzz" in rec.getMessage() for rec in caplog.records)  # the detail is in the server log


def test_validation_errors_still_never_echo_input(client):
    r = client.post(f"{B}/auth/login", json={"email": "a@b.co", "password": "TopSecret!1" * 40})
    assert "TopSecret" not in r.text


# ---------- request limits ----------
def test_oversized_body_is_rejected_before_parsing(client):
    big = json.dumps({"email": "a@b.co", "password": "x" * 70_000})
    r = client.post(f"{B}/auth/login", content=big, headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_body_just_under_the_limit_passes_the_size_gate(client):
    body = json.dumps({"email": "a@b.co", "password": "x" * 60_000})  # ~60 KB < 64 KB limit
    r = client.post(f"{B}/auth/login", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 422  # got past the size gate; field validation (max 256 chars) then rejected it
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_chunked_bodies_are_refused(client):
    r = client.post(f"{B}/auth/login", content=iter([b'{"email":', b'"a@b.co"}']), headers={"Content-Type": "application/json"})
    assert r.status_code == 411


@pytest.mark.parametrize("ctype", ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x", None])
def test_non_json_bodies_are_refused(client, ctype):
    headers = {"Content-Type": ctype} if ctype else {}
    r = client.post(f"{B}/auth/login", content=b'{"email":"a@b.co","password":"x"}', headers=headers)
    assert r.status_code == 415


def test_json_with_charset_and_empty_bodies_are_fine(client):
    ok = client.post(f"{B}/auth/login", content=b'{"email":"a@b.co","password":"x"}',
                     headers={"Content-Type": "application/json; charset=utf-8"})
    assert ok.status_code == 401
    assert client.post(f"{B}/auth/logout").status_code == 204  # no body, no content-type needed
    assert client.delete(f"{B}/users/me/sessions").status_code == 401  # bodyless DELETE reaches auth


# ---------- rate limiting ----------
def test_sliding_window_unit():
    lim = SlidingWindowLimiter()
    assert [lim.hit("k", 2, 10, now=t) for t in (0, 1)] == [0, 0]
    assert lim.hit("k", 2, 10, now=2) == 8           # third request inside the window waits for the oldest to expire
    assert lim.hit("k", 2, 10, now=10.5) == 0         # a slot freed up
    assert lim.hit("other", 2, 10, now=2) == 0        # keys are independent


def test_registration_is_limited_per_ip(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_register_per_hour", 2)
    assert register(client, email="a1@example.com").status_code == 201
    assert register(client, email="a2@example.com").status_code == 201
    r = register(client, email="a3@example.com")
    assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED" and int(r.headers["retry-after"]) > 0


def test_each_ip_address_has_its_own_budget(monkeypatch):
    import asyncio
    from app.middleware.rate_limit import RateLimitMiddleware
    monkeypatch.setattr(get_settings(), "rate_limit_register_per_hour", 1)

    async def inner(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})

    mw = RateLimitMiddleware(inner)

    async def status(ip):
        sent = []
        async def send(m): sent.append(m)
        async def receive(): return {"type": "http.request", "body": b""}
        await mw({"type": "http", "method": "POST", "path": "/api/v1/auth/register", "client": (ip, 1), "headers": []}, receive, send)
        return sent[0]["status"]

    async def run():
        return [await status("198.51.100.1"), await status("198.51.100.1"), await status("198.51.100.2")]
    assert asyncio.run(run()) == [200, 429, 200]


def test_password_reset_endpoints_are_limited_per_ip(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_forgot_per_hour", 2)
    monkeypatch.setattr(get_settings(), "rate_limit_reset_per_hour", 1)
    codes = [client.post(f"{B}/auth/forgot-password", json={"email": "x@example.com"}).status_code for _ in range(3)]
    assert codes == [202, 202, 429]
    body = {"token": "x" * 40, "new_password": "An0ther!Strong#Pass", "confirm_password": "An0ther!Strong#Pass"}
    assert [client.post(f"{B}/auth/reset-password", json=body).status_code for _ in range(2)] == [400, 429]


def test_global_limit_applies_to_all_api_calls_but_not_health(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_global_per_minute", 3)
    assert [client.get(f"{B}/auth/session").status_code for _ in range(4)] == [401, 401, 401, 429]
    assert client.get("/health").status_code == 200


def test_rate_limiting_can_be_switched_off_for_tests_only(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
    monkeypatch.setattr(get_settings(), "rate_limit_global_per_minute", 1)
    assert all(client.get(f"{B}/auth/session").status_code == 401 for _ in range(3))


# ---------- production configuration ----------
def test_good_production_config_has_no_problems():
    assert Settings(**PROD).problems_for_production() == []


@pytest.mark.parametrize("override,fragment", [
    ({"secret_key": "change-me"}, "SECRET_KEY"), ({"secret_key": "short"}, "SECRET_KEY"),
    ({"cors_origins": "http://app.example.com"}, "CORS_ORIGINS"), ({"cors_origins": "https://a.com,http://b.com"}, "CORS_ORIGINS"),
    ({"frontend_url": "http://app.example.com"}, "FRONTEND_URL"), ({"allowed_hosts": "*"}, "ALLOWED_HOSTS"),
    ({"allowed_hosts": "*.example.com"}, "ALLOWED_HOSTS"), ({"rate_limit_enabled": False}, "RATE_LIMIT"),
    ({"max_body_bytes": 50_000_000}, "MAX_BODY_BYTES")])
def test_unsafe_production_settings_are_each_reported(override, fragment):
    assert any(fragment in p for p in Settings(**{**PROD, **override}).problems_for_production())


def test_process_refuses_to_start_in_production_with_unsafe_settings(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "change-me")
    with pytest.raises(RuntimeError, match="Unsafe production configuration"):
        get_settings()
    get_settings.cache_clear()


def test_session_cookie_is_secure_in_production(client, monkeypatch):
    register(client)
    assert "secure" not in login(client).headers["set-cookie"].lower().split("; ")
    monkeypatch.setattr(get_settings(), "app_env", "production")
    sc = login(client).headers["set-cookie"].lower()
    assert "secure" in sc.split("; ") and "httponly" in sc and "samesite=lax" in sc


# ---------- data minimisation ----------
def test_cleanup_removes_only_stale_security_data(client, db):
    register(client); login(client)
    u = db.scalar(select(User)); now = utcnow()
    def sess(tag, **kw):
        return UserSession(user_id=u.id, session_token_hash=tag * 64, created_at=now - timedelta(days=40),
                           last_activity=now - timedelta(days=40), expires_at=kw.pop("expires_at", now + timedelta(hours=1)), **kw)
    db.add_all([sess("g", expires_at=now - timedelta(days=10)), sess("h", revoked_at=now - timedelta(days=10)),
                sess("j", revoked_at=now - timedelta(days=1)), sess("k", expires_at=now - timedelta(days=1)),
                PasswordResetToken(user_id=u.id, token_hash="1" * 64, created_at=now - timedelta(days=5), expires_at=now - timedelta(days=4)),
                PasswordResetToken(user_id=u.id, token_hash="2" * 64, created_at=now, expires_at=now + timedelta(minutes=15)),
                LoginAttempt(email_identifier="old@x.co", ip_address="1.1.1.1", success=False, created_at=now - timedelta(days=40)),
                LoginAttempt(email_identifier="new@x.co", ip_address="1.1.1.1", success=False, created_at=now - timedelta(days=2))])
    db.commit()
    audit_before = db.scalar(select(func.count()).select_from(AuditLog))
    result = purge_expired(db)
    assert result == {"sessions": 2, "reset_tokens": 1, "login_attempts": 1}
    left = {s.session_token_hash[0] for s in db.scalars(select(UserSession))}
    # test rows use non-hex tags (g,h,j,k) so they can never collide with the live session's random hex hash
    assert {"j", "k"} <= left and "g" not in left and "h" not in left
    assert len(left) == 3  # c, d and the live login session
    assert db.scalar(select(func.count()).select_from(PasswordResetToken)) == 1
    assert db.scalar(select(func.count()).select_from(AuditLog)) == audit_before  # audit trail untouched
    assert client.get(f"{B}/auth/session").status_code == 200  # the live session survived


def test_activity_chart_window_is_covered_by_login_attempt_retention():
    assert Settings().retention_login_attempts_days >= 30
