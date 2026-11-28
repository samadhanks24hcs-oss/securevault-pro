from datetime import timedelta

from sqlalchemy import select

from app.database.base import utcnow
from app.models import AuditLog, PasswordResetToken, User, UserSession
from app.security.passwords import hash_password, validate_password_policy, verify_password
from app.services import email_simulator
from tests.conftest import PW, login, register


# ---------- registration ----------
def test_valid_registration(client, db):
    r = register(client)
    assert r.status_code == 201
    body = r.json()
    assert body["role"] == "USER" and body["account_status"] == "ACTIVE"
    assert "password" not in str(body).lower() or "password_hash" not in body
    assert "password_hash" not in body


def test_duplicate_email_case_insensitive(client):
    assert register(client).status_code == 201
    r = register(client, email="ALICE@Example.com")
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_EXISTS"


def test_role_cannot_be_chosen(client, db):
    r = register(client, role="ADMIN")
    assert r.status_code == 422
    assert db.scalar(select(User)) is None


def test_weak_and_mismatched_passwords_rejected(client):
    assert register(client, password="short").status_code == 422
    r = client.post("/api/v1/auth/register", json={"full_name": "Bob Jones", "email": "b@example.com",
                                                    "password": PW, "confirm_password": PW + "x"})
    assert r.status_code == 422


def test_validation_errors_do_not_echo_password(client):
    r = register(client, password="weakpw-VALUE")
    assert "weakpw-VALUE" not in r.text


def test_password_stored_as_argon2id(client, db):
    register(client)
    u = db.scalar(select(User))
    assert u.password_hash.startswith("$argon2id$") and PW not in u.password_hash
    assert verify_password(u.password_hash, PW) and not verify_password(u.password_hash, "wrong")


def test_policy_rejects_name_and_email_parts():
    assert validate_password_policy("Alice!Smith#2024x", full_name="Alice Smith")
    assert validate_password_policy("johndoe!Aa1234567", email="johndoe@example.com")


def test_sql_injection_payloads_are_inert(client, db):
    register(client)
    for payload in ["' OR '1'='1", "alice@example.com'--", "x'; DROP TABLE users;--"]:
        assert login(client, email=payload, password="' OR '1'='1").status_code == 401
    assert db.scalar(select(User)) is not None


def test_xss_payload_stored_as_inert_text(client):
    r = register(client, name="<script>alert(1)</script>")
    assert r.status_code == 201
    assert r.headers["content-type"].startswith("application/json")  # never rendered as HTML by the API


# ---------- login / session ----------
def test_login_sets_secure_cookie_and_session_works(client):
    register(client)
    r = login(client)
    assert r.status_code == 200
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=lax" in sc and "path=/api" in sc
    s = client.get("/api/v1/auth/session")
    assert s.status_code == 200 and s.json()["user"]["email"] == "alice@example.com"
    assert s.json()["user"]["last_login"] is not None


def test_generic_error_for_wrong_password_and_unknown_user(client):
    register(client)
    a = login(client, password="Wrong!Password#99")
    b = login(client, email="nobody@example.com")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_session_requires_cookie(client):
    r = client.get("/api/v1/auth/session")
    assert r.status_code == 401 and r.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_session_token_stored_hashed(client, db):
    register(client)
    login(client)
    raw = client.cookies.get("sv_session")
    assert db.scalar(select(UserSession.session_token_hash)) != raw


def test_logout_revokes_server_side_and_blocks_reuse(client, db):
    register(client)
    login(client)
    raw = client.cookies.get("sv_session")
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert db.scalar(select(UserSession)).revoked_at is not None
    client.cookies.set("sv_session", raw, path="/api")  # attacker replays the old cookie
    r = client.get("/api/v1/auth/session")
    assert r.status_code == 401 and r.json()["error"]["code"] == "SESSION_EXPIRED"


def test_each_login_gets_new_session_identifier(client):
    register(client)
    login(client); a = client.cookies.get("sv_session")
    login(client); b = client.cookies.get("sv_session")
    assert a != b


def test_session_expiration(client, db):
    register(client)
    login(client)
    s = db.scalar(select(UserSession))
    s.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    r = client.get("/api/v1/auth/session")
    assert r.status_code == 401 and r.json()["error"]["code"] == "SESSION_EXPIRED"


def test_absolute_session_lifetime_cap(client, db):
    register(client)
    login(client)
    s = db.scalar(select(UserSession))
    s.created_at = utcnow() - timedelta(hours=13)
    db.commit()
    assert client.get("/api/v1/auth/session").status_code == 401


# ---------- brute force ----------
def test_progressive_throttling_blocks_even_correct_password(client):
    register(client)
    for _ in range(5):
        assert login(client, password="Wrong!Password#99").status_code == 401
    r = login(client, password="Wrong!Password#99")
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    assert login(client).status_code == 429  # correct password is also delayed


def test_successful_login_resets_email_counter(client):
    register(client)
    for _ in range(4):
        login(client, password="Wrong!Password#99")
    assert login(client).status_code == 200
    for _ in range(4):
        assert login(client, password="Wrong!Password#99").status_code == 401


# ---------- suspended accounts ----------
def test_suspended_account_cannot_login_or_use_session(client, db):
    register(client)
    login(client)
    u = db.scalar(select(User)); u.account_status = "SUSPENDED"; db.commit()
    assert client.get("/api/v1/auth/session").status_code == 403
    client.post("/api/v1/auth/logout")
    r = login(client)
    assert r.status_code == 403 and r.json()["error"]["code"] == "ACCOUNT_SUSPENDED"


def test_wrong_password_on_suspended_account_stays_generic(client, db):
    register(client)
    u = db.scalar(select(User)); u.account_status = "SUSPENDED"; db.commit()
    assert login(client, password="Wrong!Password#99").status_code == 401


# ---------- password reset ----------
def _request_link(client, email="alice@example.com"):
    client.post("/api/v1/auth/forgot-password", json={"email": email})
    return email_simulator.outbox[-1]["link"].split("token=")[1] if email_simulator.outbox else None


def test_forgot_password_response_identical_for_unknown_email(client):
    register(client)
    a = client.post("/api/v1/auth/forgot-password", json={"email": "alice@example.com"})
    b = client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert a.status_code == b.status_code == 202 and a.json() == b.json()
    assert len(email_simulator.outbox) == 1  # nothing generated for the unknown address


def test_full_reset_flow(client, db):
    register(client)
    login(client)
    old_cookie = client.cookies.get("sv_session")
    token = _request_link(client)
    assert token and db.scalar(select(PasswordResetToken.token_hash)) != token  # only hash stored
    new_pw = "An0ther!Strong#Pass"
    r = client.post("/api/v1/auth/reset-password",
                    json={"token": token, "new_password": new_pw, "confirm_password": new_pw})
    assert r.status_code == 200
    client.cookies.set("sv_session", old_cookie, path="/api")
    assert client.get("/api/v1/auth/session").status_code == 401  # old sessions revoked
    assert login(client, password=PW).status_code == 401
    assert login(client, password=new_pw).status_code == 200


def test_reset_token_is_single_use(client):
    register(client)
    token = _request_link(client)
    body = {"token": token, "new_password": "An0ther!Strong#Pass", "confirm_password": "An0ther!Strong#Pass"}
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 200
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 400


def test_reset_token_expiration(client, db):
    register(client)
    token = _request_link(client)
    t = db.scalar(select(PasswordResetToken)); t.expires_at = utcnow() - timedelta(seconds=1); db.commit()
    r = client.post("/api/v1/auth/reset-password",
                    json={"token": token, "new_password": "An0ther!Strong#Pass",
                          "confirm_password": "An0ther!Strong#Pass"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_RESET_TOKEN"


def test_new_request_invalidates_previous_token(client):
    register(client)
    first = _request_link(client)
    second = _request_link(client)
    body = lambda t: {"token": t, "new_password": "An0ther!Strong#Pass", "confirm_password": "An0ther!Strong#Pass"}
    assert client.post("/api/v1/auth/reset-password", json=body(first)).status_code == 400
    assert client.post("/api/v1/auth/reset-password", json=body(second)).status_code == 200


def test_garbage_reset_token_rejected(client):
    r = client.post("/api/v1/auth/reset-password",
                    json={"token": "x" * 40, "new_password": "An0ther!Strong#Pass",
                          "confirm_password": "An0ther!Strong#Pass"})
    assert r.status_code == 400


def test_reset_requests_are_rate_limited_per_user(client):
    register(client)
    for _ in range(5):
        client.post("/api/v1/auth/forgot-password", json={"email": "alice@example.com"})
    assert len(email_simulator.outbox) == 3


# ---------- audit ----------
def test_audit_events_recorded_without_secrets(client, db):
    register(client)
    login(client, password="Wrong!Password#99")
    login(client)
    token = _request_link(client)
    client.post("/api/v1/auth/reset-password",
                json={"token": token, "new_password": "An0ther!Strong#Pass",
                      "confirm_password": "An0ther!Strong#Pass"})
    types = {e.event_type for e in db.scalars(select(AuditLog))}
    assert {"USER_REGISTERED", "LOGIN_FAILED", "LOGIN_SUCCESS", "PASSWORD_RESET_REQUESTED",
            "PASSWORD_RESET_COMPLETED"} <= types
    dump = " ".join(str(e.event_metadata) for e in db.scalars(select(AuditLog)))
    assert PW not in dump and token not in dump and "Wrong!Password" not in dump


def test_non_email_identifier_not_persisted(client, db):
    login(client, email="MySecretPassword!123", password="x")
    e = db.scalars(select(AuditLog).where(AuditLog.event_type == "LOGIN_FAILED")).one()
    assert "mysecretpassword" not in str(e.event_metadata).lower()  # the login form lowercases emails
