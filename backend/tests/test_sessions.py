from datetime import timedelta

from sqlalchemy import select

from app.database.base import utcnow
from app.models import AuditLog, UserSession
from tests.conftest import PW, login, register

BASE = "/api/v1"
NEW_PW = "An0ther!Strong#Pass"


def two_browsers(client, client2):
    register(client)
    login(client)
    login(client2)


def listing(c):
    return c.get(f"{BASE}/users/me/sessions").json()


def test_list_marks_current_session(client, client2):
    two_browsers(client, client2)
    a, b = listing(client), listing(client2)
    assert len(a) == len(b) == 2
    assert sum(s["is_current"] for s in a) == 1 and sum(s["is_current"] for s in b) == 1
    assert [s["id"] for s in a if s["is_current"]] != [s["id"] for s in b if s["is_current"]]
    assert set(a[0]) == {"id", "created_at", "last_activity", "expires_at", "is_current"}  # no token data


def test_listing_requires_authentication(client):
    assert client.get(f"{BASE}/users/me/sessions").status_code == 401


def test_expired_and_revoked_sessions_not_listed(client, db):
    register(client)
    login(client)
    old = db.scalar(select(UserSession))
    login(client)  # second session
    old.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert len(listing(client)) == 1


def test_revoke_other_session_signs_that_browser_out(client, client2):
    two_browsers(client, client2)
    other = next(s for s in listing(client) if not s["is_current"])
    assert client.delete(f"{BASE}/users/me/sessions/{other['id']}").status_code == 204
    r = client2.get(f"{BASE}/auth/session")
    assert r.status_code == 401 and r.json()["error"]["code"] == "SESSION_EXPIRED"
    assert client.get(f"{BASE}/auth/session").status_code == 200


def test_cannot_revoke_current_session_here(client):
    register(client)
    login(client)
    me = listing(client)[0]
    r = client.delete(f"{BASE}/users/me/sessions/{me['id']}")
    assert r.status_code == 400 and r.json()["error"]["code"] == "CANNOT_REVOKE_CURRENT"


def test_cannot_revoke_another_users_session(client, client2, db):
    register(client)
    login(client)
    register(client2, email="bob@example.com", name="Bob Jones")
    login(client2, email="bob@example.com")
    bobs_id = listing(client2)[0]["id"]
    r = client.delete(f"{BASE}/users/me/sessions/{bobs_id}")
    assert r.status_code == 404  # IDOR blocked, indistinguishable from "does not exist"
    assert client.delete(f"{BASE}/users/me/sessions/999999").status_code == 404
    assert client2.get(f"{BASE}/auth/session").status_code == 200  # Bob unaffected


def test_revoke_all_other_sessions(client, client2, db):
    two_browsers(client, client2)
    r = client.delete(f"{BASE}/users/me/sessions")
    assert r.status_code == 200 and r.json() == {"revoked": 1}
    assert client2.get(f"{BASE}/auth/session").status_code == 401
    assert len(listing(client)) == 1
    types = [e.event_type for e in db.scalars(select(AuditLog))]
    assert "SESSION_REVOKED" in types


def test_revocation_endpoints_require_csrf_token(client, client2):
    two_browsers(client, client2)
    other = next(s for s in listing(client) if not s["is_current"])
    client.headers.pop("X-CSRF-Token")
    assert client.delete(f"{BASE}/users/me/sessions/{other['id']}").status_code == 403
    assert client.delete(f"{BASE}/users/me/sessions").status_code == 403


def change(c, current=PW, new=NEW_PW, confirm=None):
    return c.post(f"{BASE}/users/change-password",
                  json={"current_password": current, "new_password": new, "confirm_password": confirm or new})


def test_change_password_rotates_session_and_signs_out_others(client, client2, db):
    two_browsers(client, client2)
    old_cookie = client.cookies.get("sv_session")
    r = change(client)
    assert r.status_code == 200
    new_cookie = client.cookies.get("sv_session")
    assert new_cookie != old_cookie
    client.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    assert client.get(f"{BASE}/auth/session").status_code == 200       # rotated session works
    client.cookies.set("sv_session", old_cookie, path="/api")           # old identifier is dead
    assert client.get(f"{BASE}/auth/session").status_code == 401
    assert client2.get(f"{BASE}/auth/session").status_code == 401       # other device signed out
    assert login(client, password=PW).status_code == 401
    assert login(client, password=NEW_PW).status_code == 200


def test_rotation_preserves_original_creation_time(client, db):
    register(client)
    login(client)
    created = db.scalar(select(UserSession)).created_at
    change(client)
    rows = db.scalars(select(UserSession).order_by(UserSession.id)).all()
    assert len(rows) == 2 and rows[0].revoked_at is not None and rows[1].revoked_at is None
    assert rows[1].created_at == created  # cannot extend the 12h absolute cap by rotating


def test_change_password_rejects_wrong_current_and_weak_new(client):
    register(client)
    login(client)
    r = change(client, current="Wrong!Password#99")
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_CURRENT_PASSWORD"
    assert change(client, new="weak", confirm="weak").status_code == 422
    assert change(client, new=PW, confirm=PW).status_code == 422  # same as current
    assert change(client, new=NEW_PW, confirm=NEW_PW + "x").status_code == 422


def test_change_password_guessing_is_throttled(client):
    register(client)
    login(client)
    for _ in range(5):
        assert change(client, current="Wrong!Password#99").status_code == 400
    r = change(client, current=PW)
    assert r.status_code == 429  # even the right password waits


def test_change_password_requires_auth_and_csrf(client):
    assert change(client).status_code == 401
    register(client)
    login(client)
    client.headers.pop("X-CSRF-Token")
    assert change(client).status_code == 403


def test_password_change_audited_without_secrets(client, db):
    register(client)
    login(client)
    change(client)
    logs = db.scalars(select(AuditLog).where(AuditLog.event_type == "PASSWORD_CHANGED")).all()
    assert len(logs) == 1
    dump = str(logs[0].event_metadata)
    assert PW not in dump and NEW_PW not in dump
