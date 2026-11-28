from tests.conftest import login, register

BASE = "/api/v1"


def _signed_in(client):
    register(client)
    return login(client)


def test_state_change_without_token_is_blocked(client):
    _signed_in(client)
    client.headers.pop("X-CSRF-Token")
    r = client.post(f"{BASE}/auth/logout")
    assert r.status_code == 403 and r.json()["error"]["code"] == "CSRF_FAILED"
    assert client.get(f"{BASE}/auth/session").status_code == 200  # session untouched


def test_wrong_token_is_blocked(client):
    _signed_in(client)
    client.headers["X-CSRF-Token"] = "0" * 64
    assert client.post(f"{BASE}/auth/logout").status_code == 403


def test_token_is_bound_to_the_session(client, client2):
    _signed_in(client)
    login(client2)  # same user, different session
    client.headers["X-CSRF-Token"] = client2.headers["X-CSRF-Token"]
    assert client.post(f"{BASE}/auth/logout").status_code == 403


def test_valid_token_allows_request(client):
    _signed_in(client)
    assert client.post(f"{BASE}/auth/logout").status_code == 204


def test_session_endpoint_returns_same_token_as_login(client):
    r = _signed_in(client)
    assert client.get(f"{BASE}/auth/session").json()["csrf_token"] == r.json()["csrf_token"]


def test_cross_site_origin_is_blocked_even_for_login(client):
    register(client)
    r = client.post(f"{BASE}/auth/login", json={"email": "alice@example.com", "password": "x"},
                    headers={"Origin": "http://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "CSRF_ORIGIN"
    r = client.post(f"{BASE}/auth/login", json={"email": "alice@example.com", "password": "x"},
                    headers={"Origin": "null"})
    assert r.status_code == 403


def test_allowed_origin_passes(client):
    register(client)
    r = client.post(f"{BASE}/auth/login", json={"email": "alice@example.com", "password": "x"},
                    headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 401  # reached the app (wrong password), not blocked


def test_login_and_register_need_no_token_even_with_stale_cookie(client):
    _signed_in(client)
    client.headers.pop("X-CSRF-Token")
    assert register(client, email="bob@example.com", name="Bob Jones").status_code == 201
    assert client.post(f"{BASE}/auth/login", json={"email": "bob@example.com",
                                                   "password": "Str0ng!Passphrase#1"}).status_code == 200


def test_safe_methods_need_no_token(client):
    _signed_in(client)
    client.headers.pop("X-CSRF-Token")
    assert client.get(f"{BASE}/users/me/sessions").status_code == 200


def test_unknown_future_routes_are_protected_by_default(client):
    _signed_in(client)
    client.headers.pop("X-CSRF-Token")
    assert client.post(f"{BASE}/admin/anything", json={}).status_code == 403  # blocked before routing


def test_cors_allows_only_listed_origin(client):
    ok = client.options(f"{BASE}/auth/login", headers={"Origin": "http://localhost:5173",
                                                        "Access-Control-Request-Method": "POST"})
    bad = client.options(f"{BASE}/auth/login", headers={"Origin": "http://evil.example",
                                                         "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in bad.headers
