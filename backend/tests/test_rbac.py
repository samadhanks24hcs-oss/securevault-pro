import pytest
from sqlalchemy import func, select

from app.models import AuditLog, User, UserSession
from app.scripts.create_admin import create_admin
from app.security.passwords import hash_password, verify_password
from app.security.permissions import ROLE_PERMISSIONS, Permission, has_permission
from tests.conftest import PW, login, register

B = "/api/v1"
ADMIN_CALLS = [
    ("get", "/admin/overview", None), ("get", "/admin/users", None), ("get", "/admin/users/1", None),
    ("patch", "/admin/users/1/role", {"role": "ADMIN"}), ("patch", "/admin/users/1/status", {"status": "SUSPENDED"}),
    ("delete", "/admin/users/1/sessions", None), ("get", "/admin/audit-logs", None),
    ("get", "/admin/security-events", None),
]


def make_user(db, email, role="USER", status="ACTIVE", name="Test Person"):
    u = User(full_name=name, email=email, password_hash=hash_password(PW), role=role, account_status=status)
    db.add(u); db.commit()
    return u


def fresh(db, uid):
    db.expire_all()
    return db.get(User, uid)


def count_events(db, event_type):
    return db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.event_type == event_type))


@pytest.fixture
def admin(client, db):
    u = make_user(db, "admin@example.com", role="ADMIN", name="Ada Admin")
    assert login(client, email="admin@example.com").status_code == 200
    return u


@pytest.fixture
def member(client2, db):
    u = make_user(db, "bob@example.com", name="Bob Jones")
    assert login(client2, email="bob@example.com").status_code == 200
    return u


# ---------- permission map ----------
def test_unknown_role_is_denied_everything():
    assert not any(has_permission("GUEST", p) for p in Permission)
    assert not has_permission("", Permission.PROFILE_READ)


def test_admin_is_superset_of_user_and_user_has_no_admin_permissions():
    assert ROLE_PERMISSIONS["USER"] < ROLE_PERMISSIONS["ADMIN"]
    assert not any(p.value.startswith(("admin:", "users:", "audit:")) for p in ROLE_PERMISSIONS["USER"])


# ---------- user vs admin endpoints ----------
@pytest.mark.parametrize("method,path,body", ADMIN_CALLS)
def test_unauthenticated_gets_401(client, method, path, body):
    assert client.request(method, B + path, json=body).status_code == 401


def test_user_denied_on_every_admin_endpoint_and_attempts_are_audited(client2, member, db):
    for method, path, body in ADMIN_CALLS:
        r = client2.request(method, B + path, json=body)
        assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN", path
    assert count_events(db, "UNAUTHORIZED_ACCESS_ATTEMPT") == len(ADMIN_CALLS)
    e = db.scalars(select(AuditLog).where(AuditLog.event_type == "UNAUTHORIZED_ACCESS_ATTEMPT")).first()
    assert e.user_id == member.id and e.event_metadata["role"] == "USER"


def test_admin_can_reach_admin_endpoints(client, admin):
    for path in ["/admin/overview", "/admin/users", f"/admin/users/{admin.id}", "/admin/audit-logs",
                 "/admin/security-events"]:
        assert client.get(B + path).status_code == 200, path


def test_user_cannot_escalate_own_role(client2, member, db):
    r = client2.patch(f"{B}/admin/users/{member.id}/role", json={"role": "ADMIN"})
    assert r.status_code == 403
    assert fresh(db, member.id).role == "USER"


def test_admin_endpoints_require_csrf_token(client, admin, member):
    client.headers.pop("X-CSRF-Token")
    assert client.patch(f"{B}/admin/users/{member.id}/status", json={"status": "SUSPENDED"}).status_code == 403


def test_role_is_read_from_database_every_request(client2, client, member, admin, db):
    assert client2.get(f"{B}/admin/overview").status_code == 403
    u = fresh(db, member.id); u.role = "ADMIN"; db.commit()  # same session, new privileges: effective at once
    assert client2.get(f"{B}/admin/overview").status_code == 200
    u = fresh(db, member.id); u.role = "USER"; db.commit()
    assert client2.get(f"{B}/admin/overview").status_code == 403


# ---------- own profile ----------
def test_user_reads_and_updates_own_profile(client2, member):
    assert client2.get(f"{B}/users/me").json()["email"] == "bob@example.com"
    r = client2.patch(f"{B}/users/me", json={"full_name": "  Robert Jones "})
    assert r.status_code == 200 and r.json()["full_name"] == "Robert Jones"


@pytest.mark.parametrize("field,value", [("role", "ADMIN"), ("account_status", "ACTIVE"), ("email", "x@example.com"),
                                         ("password_hash", "x"), ("id", 99), ("last_login", None)])
def test_protected_fields_cannot_be_mass_assigned(client2, member, db, field, value):
    r = client2.patch(f"{B}/users/me", json={"full_name": "Bob Jones", field: value})
    assert r.status_code == 422
    u = fresh(db, member.id)
    assert u.role == "USER" and u.email == "bob@example.com" and u.id == member.id


# ---------- role management ----------
def test_admin_promotes_user_and_target_must_reauthenticate(client, client2, admin, member, db):
    r = client.patch(f"{B}/admin/users/{member.id}/role", json={"role": "ADMIN"})
    assert r.status_code == 200 and r.json()["role"] == "ADMIN"
    assert client2.get(f"{B}/auth/session").status_code == 401  # sessions revoked on privilege change
    login(client2, email="bob@example.com")
    assert client2.get(f"{B}/admin/overview").status_code == 200
    e = db.scalars(select(AuditLog).where(AuditLog.event_type == "ROLE_CHANGED")).one()
    assert e.user_id == admin.id and e.event_metadata["target_user_id"] == member.id
    assert e.event_metadata["from"] == "USER" and e.event_metadata["to"] == "ADMIN"


def test_same_role_is_a_noop_without_audit(client, admin, member, db):
    assert client.patch(f"{B}/admin/users/{member.id}/role", json={"role": "USER"}).status_code == 200
    assert count_events(db, "ROLE_CHANGED") == 0


def test_invalid_role_and_unknown_fields_rejected(client, admin, member):
    assert client.patch(f"{B}/admin/users/{member.id}/role", json={"role": "ROOT"}).status_code == 422
    assert client.patch(f"{B}/admin/users/{member.id}/role", json={"role": "USER", "x": 1}).status_code == 422
    assert client.patch(f"{B}/admin/users/9999/role", json={"role": "USER"}).status_code == 404


def test_last_active_admin_cannot_be_demoted(client, admin, db):
    r = client.patch(f"{B}/admin/users/{admin.id}/role", json={"role": "USER"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "LAST_ADMIN"
    assert fresh(db, admin.id).role == "ADMIN"


def test_suspended_admin_does_not_count_as_an_active_admin(client, admin, db):
    make_user(db, "ghost@example.com", role="ADMIN", status="SUSPENDED")
    assert client.patch(f"{B}/admin/users/{admin.id}/role", json={"role": "USER"}).status_code == 409


def test_admin_can_self_demote_when_another_active_admin_exists(client, admin, db):
    make_user(db, "second@example.com", role="ADMIN")
    assert client.patch(f"{B}/admin/users/{admin.id}/role", json={"role": "USER"}).status_code == 200
    assert fresh(db, admin.id).role == "USER"
    assert client.get(f"{B}/admin/overview").status_code == 403  # lost access immediately


def test_admin_can_demote_another_admin(client, admin, db):
    other = make_user(db, "second@example.com", role="ADMIN")
    assert client.patch(f"{B}/admin/users/{other.id}/role", json={"role": "USER"}).status_code == 200


# ---------- suspend / reactivate ----------
def test_suspend_blocks_sessions_and_login_then_reactivate(client, client2, admin, member, db):
    r = client.patch(f"{B}/admin/users/{member.id}/status", json={"status": "SUSPENDED", "reason": "abuse"})
    assert r.status_code == 200 and r.json()["account_status"] == "SUSPENDED"
    assert client2.get(f"{B}/auth/session").status_code == 401
    assert login(client2, email="bob@example.com").status_code == 403
    e = db.scalars(select(AuditLog).where(AuditLog.event_type == "ACCOUNT_SUSPENDED")).one()
    assert e.event_metadata["reason"] == "abuse" and e.user_id == admin.id
    assert client.patch(f"{B}/admin/users/{member.id}/status", json={"status": "ACTIVE"}).status_code == 200
    assert login(client2, email="bob@example.com").status_code == 200
    assert count_events(db, "ACCOUNT_REACTIVATED") == 1


def test_admin_cannot_suspend_self(client, admin, db):
    r = client.patch(f"{B}/admin/users/{admin.id}/status", json={"status": "SUSPENDED"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "CANNOT_SUSPEND_SELF"


def test_last_active_admin_cannot_be_suspended_by_another_admin_path(client, admin, db):
    # Defence in depth: exercise the guard directly (the API blocks self-suspension earlier).
    from app.core.errors import ApiError
    from app.services import admin_service
    sess = db.scalar(select(UserSession))
    other = make_user(db, "other@example.com", role="USER")
    with pytest.raises(ApiError) as exc:
        admin_service.set_status(db, sess, other, admin.id, "SUSPENDED", None, "127.0.0.1")
    assert exc.value.code == "LAST_ADMIN"
    assert fresh(db, admin.id).account_status == "ACTIVE"


def test_invalid_status_and_reason_validation(client, admin, member):
    assert client.patch(f"{B}/admin/users/{member.id}/status", json={"status": "BANNED"}).status_code == 422
    assert client.patch(f"{B}/admin/users/{member.id}/status",
                        json={"status": "SUSPENDED", "reason": "x" * 201}).status_code == 422


def test_admin_revokes_user_sessions(client, client2, admin, member, db):
    r = client.delete(f"{B}/admin/users/{member.id}/sessions")
    assert r.status_code == 200 and r.json() == {"revoked": 1}
    assert client2.get(f"{B}/auth/session").status_code == 401
    assert client.get(f"{B}/auth/session").status_code == 200  # admin untouched
    e = db.scalars(select(AuditLog).where(AuditLog.event_type == "SESSION_REVOKED")).one()
    assert e.event_metadata["by"] == "admin"


# ---------- user listing ----------
@pytest.fixture
def populated(db):
    for i, (n, e, role, st) in enumerate([("Carol White", "carol@example.com", "USER", "ACTIVE"),
                                          ("Dave Black", "dave@corp.example", "USER", "SUSPENDED"),
                                          ("Erin 100%", "erin_x@example.com", "ADMIN", "ACTIVE")]):
        make_user(db, e, role=role, status=st, name=n)


def ids(r):
    return [u["email"] for u in r.json()["items"]]


def test_search_filter_sort_paginate(client, admin, populated):
    assert ids(client.get(f"{B}/admin/users", params={"q": "carol"})) == ["carol@example.com"]
    assert ids(client.get(f"{B}/admin/users", params={"q": "CORP"})) == ["dave@corp.example"]
    assert ids(client.get(f"{B}/admin/users", params={"status": "SUSPENDED"})) == ["dave@corp.example"]
    assert set(ids(client.get(f"{B}/admin/users", params={"role": "ADMIN"}))) == {"admin@example.com", "erin_x@example.com"}
    asc = ids(client.get(f"{B}/admin/users", params={"sort_by": "email", "order": "asc"}))
    assert asc == sorted(asc)
    p = client.get(f"{B}/admin/users", params={"page_size": 2, "page": 2, "sort_by": "email", "order": "asc"}).json()
    assert p["total"] == 4 and len(p["items"]) == 2 and p["page"] == 2


def test_like_wildcards_in_search_are_treated_literally(client, admin, populated):
    assert ids(client.get(f"{B}/admin/users", params={"q": "%"})) == ["erin_x@example.com"]  # only the literal '%'
    assert ids(client.get(f"{B}/admin/users", params={"q": "_"})) == ["erin_x@example.com"]
    assert client.get(f"{B}/admin/users", params={"q": "' OR 1=1 --"}).json()["total"] == 0


def test_listing_validates_parameters_and_hides_hashes(client, admin, populated):
    for params in [{"sort_by": "password_hash"}, {"order": "sideways"}, {"page_size": 101}, {"page": 0},
                   {"role": "ROOT"}, {"status": "x"}]:
        assert client.get(f"{B}/admin/users", params=params).status_code == 422, params
    r = client.get(f"{B}/admin/users")
    assert "password" not in r.text.lower() and "argon2" not in r.text


def test_user_detail_has_real_counts(client, client2, admin, member, db):
    login(client2, email="bob@example.com", password="Wrong!Password#99")
    d = client.get(f"{B}/admin/users/{member.id}").json()
    assert d["active_sessions"] == 1 and d["failed_logins_24h"] == 1


# ---------- overview / audit / security events ----------
def test_overview_numbers_come_from_the_database(client, client2, admin, member, populated, db):
    login(client2, email="bob@example.com", password="Wrong!Password#99")
    o = client.get(f"{B}/admin/overview").json()
    assert o["total_users"] == db.scalar(select(func.count()).select_from(User)) == 5
    assert o["suspended_accounts"] == 1 and o["active_accounts"] == 4 and o["administrators"] == 2
    assert o["active_sessions"] == 2 and o["failed_logins_24h"] == 1 and o["recent_registrations_7d"] == 5
    assert o["security_events_24h"] >= 1


def test_audit_log_filtering_and_search(client, client2, admin, member, db):
    login(client2, email="bob@example.com", password="Wrong!Password#99")
    r = client.get(f"{B}/admin/audit-logs", params={"event_type": "LOGIN_FAILED"}).json()
    assert r["total"] == 1 and r["items"][0]["user_email"] == "bob@example.com"
    assert client.get(f"{B}/admin/audit-logs", params={"q": "bob@example"}).json()["total"] >= 1
    assert client.get(f"{B}/admin/audit-logs", params={"event_type": "NOT_AN_EVENT"}).status_code == 422
    assert client.get(f"{B}/admin/audit-logs", params={"date_from": "2999-01-01T00:00:00"}).json()["total"] == 0
    assert client.get(f"{B}/admin/audit-logs", params={"date_from": "2000-01-01T00:00:00Z"}).json()["total"] > 0


def test_audit_logs_cannot_be_modified_through_the_api(client, admin):
    for method in ("post", "put", "patch", "delete"):
        r = client.request(method, f"{B}/admin/audit-logs", json={})
        assert r.status_code in (404, 405), method


def test_security_events_only_include_security_types_and_flag_repeated_failures(client, client2, admin, member, db):
    for _ in range(3):
        login(client2, email="bob@example.com", password="Wrong!Password#99")
    r = client.get(f"{B}/admin/security-events").json()
    types = {e["event_type"] for e in r["items"]}
    assert types and "USER_REGISTERED" not in types and "LOGIN_SUCCESS" not in types and "LOGIN_FAILED" in types
    assert r["repeated_failures"][0]["email_identifier"] == "bob@example.com" and r["repeated_failures"][0]["count"] == 3


# ---------- bootstrap CLI ----------
def test_create_admin_hashes_password_and_enforces_policy(db):
    u = create_admin(db, "Root Person", "Root@Example.com", "Str0ng!Admin#Passphrase")
    assert u.role == "ADMIN" and u.email == "root@example.com"
    assert u.password_hash.startswith("$argon2id$") and verify_password(u.password_hash, "Str0ng!Admin#Passphrase")
    with pytest.raises(ValueError):
        create_admin(db, "Weak Person", "weak@example.com", "short")
    with pytest.raises(ValueError):
        create_admin(db, "Root Person", "root@example.com", "Str0ng!Admin#Passphrase")  # duplicate


def test_public_registration_can_never_create_an_admin(client, db):
    assert register(client, role="ADMIN").status_code == 422
    assert register(client).status_code == 201
    assert db.scalar(select(User)).role == "USER"
