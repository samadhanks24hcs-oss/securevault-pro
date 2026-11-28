"""Gap-closing tests found by the Stage 10 review: race conditions, brute-force variants, upgrade paths,
production-only behaviour, injection/XSS sweeps across every input surface, and the CLI tools."""
import asyncio
import json
import logging
import sys
from datetime import timedelta

import pytest
from argon2 import PasswordHasher
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.errors import ApiError
from app.database.base import utcnow
from app.middleware import rate_limit
from app.middleware.limits import RequestLimitsMiddleware
from app.models import AuditLog, LoginAttempt, PasswordResetToken, User, UserSession
from app.repositories import reset_tokens, users
from app.scripts import cleanup, create_admin
from app.security import passwords
from app.services import auth_service, email_simulator
from tests.conftest import PW, login, register

B = "/api/v1"
NEW_PW = "An0ther!Strong#Pass"


def make_user(db, email, role="USER", status="ACTIVE", name="Test Person", pw=PW):
    u = User(full_name=name, email=email, password_hash=passwords.hash_password(pw), role=role, account_status=status)
    db.add(u); db.commit()
    return u


# ====================== brute force ======================
def test_ip_level_throttle_blocks_password_spraying_across_many_accounts(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "login_ip_fail_threshold", 5)
    for i in range(5):  # one guess per account: no single account trips its own limit
        assert login(client, email=f"victim{i}@example.com", password="Guess!Guess#1234").status_code == 401
    r = login(client, email="victim99@example.com", password="Guess!Guess#1234")
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_ip_throttle_also_delays_a_correct_login_from_that_address(client, db, monkeypatch):
    make_user(db, "real@example.com")
    monkeypatch.setattr(get_settings(), "login_ip_fail_threshold", 3)
    for i in range(3):
        login(client, email=f"x{i}@example.com", password="Guess!Guess#1234")
    assert login(client, email="real@example.com").status_code == 429  # documented NAT trade-off


def test_account_throttle_follows_the_account_across_many_addresses(db):
    make_user(db, "target@example.com")
    for i in range(5):
        with pytest.raises(ApiError) as e:
            auth_service.login(db, "target@example.com", "Wrong!Password#99", f"198.51.100.{i}")
        assert e.value.code == "INVALID_CREDENTIALS"
    with pytest.raises(ApiError) as e:  # a sixth, never-seen address is refused too
        auth_service.login(db, "target@example.com", PW, "203.0.113.200")
    assert e.value.status_code == 429


def test_throttle_delay_grows_with_continued_failures_and_is_capped(db):
    from app.services import throttle_service
    now = utcnow()
    fails = lambda n: [now - timedelta(seconds=1)] * n
    waits = [throttle_service._retry_after(fails(n), 5, now) for n in (4, 5, 6, 7, 30)]
    assert waits[0] == 0 and waits[1] < waits[2] < waits[3]
    assert waits[4] <= get_settings().throttle_max_seconds


def test_throttled_attempts_are_not_recorded_so_attackers_cannot_extend_a_delay(client, db):
    make_user(db, "v@example.com")
    for _ in range(5):
        login(client, email="v@example.com", password="Wrong!Password#99")
    n = db.scalar(select(func.count()).select_from(LoginAttempt))
    for _ in range(10):
        assert login(client, email="v@example.com", password="Wrong!Password#99").status_code == 429
    assert db.scalar(select(func.count()).select_from(LoginAttempt)) == n


# ====================== races and single-use guarantees ======================
def test_concurrent_duplicate_registration_returns_conflict_not_500(client, db, monkeypatch):
    make_user(db, "alice@example.com")
    monkeypatch.setattr(users, "get_by_email", lambda *_: None)  # the pre-check "missed" the other request
    r = register(client)
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_EXISTS"
    assert db.scalar(select(func.count()).select_from(User)) == 1


def test_losing_a_reset_token_race_changes_nothing(client, db, monkeypatch):
    register(client); login(client)
    client.post(f"{B}/auth/forgot-password", json={"email": "alice@example.com"})
    token = email_simulator.outbox[-1]["link"].split("token=")[1]
    before = db.scalar(select(User.password_hash))
    monkeypatch.setattr(reset_tokens, "consume", lambda *_: False)  # another request consumed it first
    r = client.post(f"{B}/auth/reset-password", json={"token": token, "new_password": NEW_PW, "confirm_password": NEW_PW})
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_RESET_TOKEN"
    db.expire_all()
    assert db.scalar(select(User.password_hash)) == before
    assert db.scalar(select(UserSession.revoked_at)) is None  # no sessions revoked either
    assert client.get(f"{B}/auth/session").status_code == 200


def test_reset_is_refused_for_an_account_suspended_after_the_link_was_issued(client, db):
    register(client)
    client.post(f"{B}/auth/forgot-password", json={"email": "alice@example.com"})
    token = email_simulator.outbox[-1]["link"].split("token=")[1]
    u = db.scalar(select(User)); u.account_status = "SUSPENDED"; db.commit()
    r = client.post(f"{B}/auth/reset-password", json={"token": token, "new_password": NEW_PW, "confirm_password": NEW_PW})
    assert r.status_code == 400
    db.expire_all()
    assert passwords.verify_password(db.scalar(select(User.password_hash)), PW)


def test_no_reset_link_is_generated_for_a_suspended_account(client, db):
    make_user(db, "sus@example.com", status="SUSPENDED")
    assert client.post(f"{B}/auth/forgot-password", json={"email": "sus@example.com"}).status_code == 202
    assert email_simulator.outbox == [] and db.scalar(select(func.count()).select_from(PasswordResetToken)) == 0


# ====================== upgrade paths and production-only behaviour ======================
def test_weaker_legacy_hashes_are_upgraded_transparently_on_login(client, db):
    weak = PasswordHasher(time_cost=1, memory_cost=8 * 1024, parallelism=1).hash(PW)
    make_user(db, "legacy@example.com"); u = db.scalar(select(User)); u.password_hash = weak; db.commit()
    assert passwords.needs_rehash(weak)
    assert login(client, email="legacy@example.com").status_code == 200
    db.expire_all()
    new = db.scalar(select(User.password_hash))
    assert new != weak and not passwords.needs_rehash(new) and passwords.verify_password(new, PW)


def test_production_never_prints_or_stores_a_reset_link(client, db, monkeypatch, caplog):
    monkeypatch.setattr(get_settings(), "app_env", "production")
    make_user(db, "prod@example.com")
    with caplog.at_level(logging.DEBUG):
        r = client.post(f"{B}/auth/forgot-password", json={"email": "prod@example.com"})
    assert r.status_code == 202 and email_simulator.outbox == []
    assert "reset-password?token" not in caplog.text and "DEV EMAIL SIMULATION" not in caplog.text
    assert "NOT delivered" in caplog.text  # honest about the missing email provider


def test_development_simulation_is_clearly_labelled(client, db, caplog):
    make_user(db, "dev@example.com")
    with caplog.at_level(logging.WARNING):
        client.post(f"{B}/auth/forgot-password", json={"email": "dev@example.com"})
    assert "DEV EMAIL SIMULATION (no email was sent)" in caplog.text


# ====================== validation edge cases ======================
@pytest.mark.parametrize("pw,fragment", [("aA1!" + "x" * 130, "at most"), ("ABCDEFGH1234!!!!", "lowercase"),
                                         ("password1234", "common"), ("Welcome12345", "common")])
def test_password_policy_edge_cases(pw, fragment):
    assert any(fragment in p.lower() for p in passwords.validate_password_policy(pw))


def test_names_made_only_of_control_characters_are_rejected(client):
    assert register(client, name="\x00\x01\x02 A\x03").status_code == 422
    assert register(client, name="\x00\x01  ").status_code == 422


def test_login_is_case_and_whitespace_insensitive_for_email(client):
    register(client)
    assert login(client, email="  ALICE@Example.COM ").status_code == 200


def test_unicode_names_and_emails_round_trip(client):
    assert register(client, name="Zoë Müller-Åström 李雷", email="zoe@example.com").json()["full_name"] == "Zoë Müller-Åström 李雷"


def test_logging_out_twice_and_with_garbage_cookies_is_harmless(client):
    register(client); login(client)
    assert client.post(f"{B}/auth/logout").status_code == 204
    assert client.post(f"{B}/auth/logout").status_code == 204
    client.cookies.set("sv_session", "not-a-real-token", path="/api")
    assert client.post(f"{B}/auth/logout", headers={"X-CSRF-Token": "x"}).status_code in (204, 403)
    assert client.get(f"{B}/auth/session").status_code == 401


# ====================== admin edge cases ======================
@pytest.fixture
def admin(client, db):
    u = make_user(db, "admin@example.com", role="ADMIN", name="Ada Root")
    login(client, email="admin@example.com")
    return u


def test_admin_detail_and_actions_on_missing_users_return_404(client, admin):
    assert client.get(f"{B}/admin/users/99999").status_code == 404
    assert client.patch(f"{B}/admin/users/99999/status", json={"status": "SUSPENDED"}).status_code == 404
    assert client.delete(f"{B}/admin/users/99999/sessions").status_code == 404


def test_setting_the_same_status_is_a_noop_without_audit_noise(client, admin, db):
    u = make_user(db, "u@example.com")
    assert client.patch(f"{B}/admin/users/{u.id}/status", json={"status": "ACTIVE"}).status_code == 200
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.event_type == "ACCOUNT_REACTIVATED")) == 0


def test_audit_log_user_and_date_upper_bound_filters(client, admin, db):
    u = make_user(db, "u@example.com")
    login(client, email="u@example.com", password="Wrong!Password#99")
    only_u = client.get(f"{B}/admin/audit-logs", params={"user_id": u.id}).json()
    assert only_u["total"] >= 1 and {i["user_id"] for i in only_u["items"]} == {u.id}
    assert client.get(f"{B}/admin/audit-logs", params={"date_to": "2000-01-01T00:00:00Z"}).json()["total"] == 0


@pytest.mark.parametrize("body", [{"role": "ADMIN", "account_status": "ACTIVE"}, {"role": "USER", "id": 1}, {"status": "ACTIVE", "role": "ADMIN"}])
def test_admin_endpoints_reject_unexpected_fields(client, admin, db, body):
    u = make_user(db, "t@example.com")
    path = "role" if "role" in body and "status" not in body else "status"
    assert client.patch(f"{B}/admin/users/{u.id}/{path}", json=body).status_code == 422


# ====================== limits at the edges ======================
def test_invalid_content_length_header_is_rejected():
    sent = []

    async def inner(scope, receive, send): sent.append("reached-app")
    async def send(m): sent.append(m)
    async def receive(): return {"type": "http.request", "body": b""}
    scope = {"type": "http", "method": "POST", "path": "/api/v1/auth/login", "headers": [(b"content-length", b"abc")]}
    asyncio.run(RequestLimitsMiddleware(inner, 1000)(scope, receive, send))
    assert "reached-app" not in sent and sent[0]["status"] == 400


def test_rate_limiter_memory_is_bounded_under_address_spraying(monkeypatch):
    monkeypatch.setattr(rate_limit, "MAX_KEYS", 20)
    lim = rate_limit.SlidingWindowLimiter()
    for i in range(200):
        lim.hit(f"ip-{i}", 5, 1.0, now=float(i) * 2)  # each key expires before the next arrives
    assert len(lim._hits) <= 21


# ====================== injection sweep: every input surface ======================
SQLI = ["' OR '1'='1", "'; DROP TABLE users; --", "\" OR \"\"=\"", "1; SELECT pg_sleep(5)--", "' UNION SELECT password_hash FROM users--",
        "admin'--", "%' OR 1=1 --", "\\'; DELETE FROM audit_logs; --", "1 OR 1=1", "${7*7}", "{{7*7}}", "'||(SELECT 1)||'"]


def tables_intact(db):
    from sqlalchemy import inspect
    names = set(inspect(db.get_bind()).get_table_names())
    return {"users", "sessions", "audit_logs", "login_attempts", "password_reset_tokens"} <= names


@pytest.mark.parametrize("payload", SQLI)
def test_sql_injection_payloads_on_public_endpoints(client, db, monkeypatch, payload):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
    monkeypatch.setattr(get_settings(), "login_fail_threshold", 10_000)
    monkeypatch.setattr(get_settings(), "login_ip_fail_threshold", 10_000)
    register(client)
    before = db.scalar(select(func.count()).select_from(User))
    responses = [
        login(client, email=payload, password=payload),
        client.post(f"{B}/auth/forgot-password", json={"email": payload}),
        client.post(f"{B}/auth/reset-password", json={"token": payload * 5, "new_password": NEW_PW, "confirm_password": NEW_PW}),
        register(client, name=payload + " Name", email="inj@example.com", password=payload + "Aa1!aaaaaaaa"),
        client.get(f"{B}/auth/session", headers={"Cookie": f"sv_session={payload}"}),
        client.get(f"{B}/{payload}"),
    ]
    assert all(r.status_code < 500 for r in responses), [r.status_code for r in responses]
    assert responses[0].status_code in (401, 422)  # never authenticates
    assert tables_intact(db)
    assert db.scalar(select(func.count()).select_from(User)) in (before, before + 1)
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.event_type == "LOGIN_SUCCESS")) == 0


@pytest.mark.parametrize("payload", SQLI)
def test_sql_injection_payloads_on_admin_query_parameters(client, admin, db, payload):
    for params in ({"q": payload}, {"sort_by": payload}, {"role": payload}, {"status": payload}, {"order": payload}, {"page": payload}):
        assert client.get(f"{B}/admin/users", params=params).status_code in (200, 422)
    for params in ({"q": payload}, {"event_type": payload}, {"user_id": payload}, {"date_from": payload}):
        assert client.get(f"{B}/admin/audit-logs", params=params).status_code in (200, 422)
        assert client.get(f"{B}/admin/security-events", params=params).status_code in (200, 422)
        assert client.get(f"{B}/admin/audit-logs/export", params=params).status_code in (200, 422)
    for path in (f"/admin/users/{payload}", f"/admin/users/{payload}/role", f"/users/me/sessions/{payload}"):
        assert client.get(B + path).status_code in (404, 405, 422)
    assert tables_intact(db)
    assert db.scalar(select(func.count()).select_from(User)) == 1  # nothing was dropped or added


def test_search_returning_data_for_a_like_injection_shows_only_literal_matches(client, admin, db):
    make_user(db, "carol@example.com", name="Carol White")
    r = client.get(f"{B}/admin/users", params={"q": "%' OR 1=1 --"}).json()
    assert r["total"] == 0  # the payload is searched for literally, it does not widen the query


# ====================== XSS sweep (server side: data is stored as text, never interpreted) ======================
XSS = ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "\"><svg/onload=alert(1)>", "javascript:alert(1)",
       "<iframe src=//evil.example>", "'-alert(1)-'", "<a href=\"javascript:alert(1)\">x</a>"]


@pytest.mark.parametrize("payload", XSS)
def test_xss_payloads_are_stored_inertly_and_served_as_json_only(client, admin, db, monkeypatch, payload):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
    name = f"{payload} Eve"[:100]
    r = register(client, name=name, email="eve@example.com")
    assert r.status_code == 201 and r.json()["full_name"] == name.strip()
    for resp in (client.get(f"{B}/admin/users"), client.get(f"{B}/admin/audit-logs"), client.get(f"{B}/admin/audit-logs/export")):
        assert resp.status_code == 200 and "nosniff" == resp.headers["x-content-type-options"]
        assert resp.headers["content-type"].split(";")[0] in ("application/json", "text/csv")
        assert "default-src 'none'" in resp.headers["content-security-policy"]  # nothing could execute even if rendered


@pytest.mark.parametrize("payload", XSS)
def test_payloads_in_urls_and_params_are_never_reflected(client, payload):
    for r in (client.get(f"{B}/{payload}"), client.get(f"{B}/auth/session", params={"x": payload}),
              client.post(f"{B}/auth/login", json={"email": payload, "password": payload})):
        assert payload not in r.text
        assert r.headers["content-type"].startswith("application/json")


def test_login_failed_audit_entries_cannot_smuggle_markup_as_identifiers(client, db):
    login(client, email="<script>alert(1)</script>@evil.example", password="x")
    meta = db.scalars(select(AuditLog).where(AuditLog.event_type == "LOGIN_FAILED")).one().event_metadata
    assert meta["email"] == "<script>alert(1)</script>@evil.example"  # stored verbatim as text; JSON-encoded on output
    assert "\n" not in meta["email"]


# ====================== CLI tools ======================
@pytest.fixture
def cli_db(engine, monkeypatch):
    import app.database.session as session_mod
    monkeypatch.setattr(session_mod, "SessionLocal", sessionmaker(bind=engine, expire_on_commit=False))
    return engine


def run_create_admin(monkeypatch, capsys, argv, passwords_):
    pw = iter(passwords_)
    monkeypatch.setattr(create_admin.getpass, "getpass", lambda *_: next(pw))
    monkeypatch.setattr(sys, "argv", ["create_admin", *argv])
    code = create_admin.main()
    return code, capsys.readouterr().out


def test_create_admin_cli_happy_path_and_failures(cli_db, db, monkeypatch, capsys):
    good = "Str0ng!Vault#Passphrase"
    code, out = run_create_admin(monkeypatch, capsys, ["--email", "Root@Example.com", "--name", "Root Person"], [good, good])
    assert code == 0 and "root@example.com" in out
    db.expire_all()
    u = db.scalar(select(User)); assert u.role == "ADMIN" and u.password_hash.startswith("$argon2id$")
    assert run_create_admin(monkeypatch, capsys, ["--email", "x@example.com", "--name", "X Person"], [good, "different"])[0] == 1
    assert run_create_admin(monkeypatch, capsys, ["--email", "y@example.com", "--name", "Y Person"], ["weak", "weak"])[0] == 1
    code, out = run_create_admin(monkeypatch, capsys, ["--email", "root@example.com", "--name", "Root Person"], [good, good])
    assert code == 1 and "already exists" in out


def test_cleanup_cli_reports_counts(cli_db, monkeypatch, capsys):
    cleanup.main()
    assert capsys.readouterr().out.startswith("Removed: 0 sessions, 0 reset tokens, 0 login attempts")


# ====================== gaps found by the mutation check ======================
@pytest.mark.parametrize("pw,ok", [("Aa1!aaaaaaa", False),   # 11 characters: every class present, one short
                                   ("Aa1!aa", False), ("Aa1!aaaaaaaa", True),  # 12 characters is the minimum
                                   ("Aa1!" + "a" * 124, True), ("Aa1!" + "a" * 125, False)])  # 128 max
def test_password_length_boundaries_are_enforced_by_the_server(client, pw, ok):
    r = register(client, password=pw)
    assert (r.status_code == 201) is ok, r.text
    assert (passwords.validate_password_policy(pw, full_name="Zed Q", email="zq@example.com") == []) is ok


def test_password_change_and_reset_enforce_the_same_minimum(client):
    register(client); login(client)
    short = "Aa1!aaaaaaa"
    r = client.post(f"{B}/users/change-password", json={"current_password": PW, "new_password": short, "confirm_password": short})
    assert r.status_code == 422
    client.post(f"{B}/auth/forgot-password", json={"email": "alice@example.com"})
    token = email_simulator.outbox[-1]["link"].split("token=")[1]
    assert client.post(f"{B}/auth/reset-password", json={"token": token, "new_password": short, "confirm_password": short}).status_code == 422


def test_a_pasted_password_in_the_email_box_is_never_persisted_anywhere(client, db):
    secret = "my-SECRET-passw0rd-no-at-sign"   # the form lowercases emails, so compare case-insensitively
    login(client, email=secret, password="x")
    stored = " ".join(str(e.event_metadata) for e in db.scalars(select(AuditLog))).lower()
    stored += " ".join(a.email_identifier for a in db.scalars(select(LoginAttempt))).lower()
    assert "secret" not in stored and "[invalid-identifier]" in stored


def test_consuming_a_reset_token_is_atomic_so_only_one_caller_can_win(db):
    now = utcnow()
    u = make_user(db, "r@example.com")
    t = reset_tokens.add(db, PasswordResetToken(user_id=u.id, token_hash="z" * 64, created_at=now, expires_at=now + timedelta(minutes=15)))
    db.commit()
    assert [reset_tokens.consume(db, t.id, now) for _ in range(3)] == [True, False, False]
