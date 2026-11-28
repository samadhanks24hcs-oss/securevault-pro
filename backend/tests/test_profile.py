from sqlalchemy import select

from app.models import User
from tests.conftest import PW, login, register

B = "/api/v1"


def signed_in(c, email="alice@example.com", name="Alice Smith"):
    register(c, email=email, name=name)
    login(c, email=email)


def test_update_phone_and_clear_it(client):
    signed_in(client)
    assert client.patch(f"{B}/users/me", json={"phone": "+91 98765-43210"}).json()["phone"] == "+91 98765-43210"
    assert client.patch(f"{B}/users/me", json={"phone": ""}).json()["phone"] is None
    assert client.get(f"{B}/users/me").json()["full_name"] == "Alice Smith"  # untouched by partial update


def test_invalid_phone_and_empty_body_rejected(client):
    signed_in(client)
    for bad in ["abc", "12", "1" * 20, "<script>1234567</script>"]:
        assert client.patch(f"{B}/users/me", json={"phone": bad}).status_code == 422, bad
    assert client.patch(f"{B}/users/me", json={}).status_code == 422
    assert client.patch(f"{B}/users/me", json={"full_name": None}).status_code == 422


def test_password_changed_at_tracks_changes(client, db):
    signed_in(client)
    first = client.get(f"{B}/users/me").json()["password_changed_at"]
    assert first is not None
    client.post(f"{B}/users/change-password", json={"current_password": PW, "new_password": "An0ther!Strong#Pass",
                                                     "confirm_password": "An0ther!Strong#Pass"})
    client.headers["X-CSRF-Token"] = client.get(f"{B}/auth/session").json()["csrf_token"]
    assert client.get(f"{B}/users/me").json()["password_changed_at"] > first


def test_activity_lists_only_own_events_without_internal_fields(client, client2):
    signed_in(client)
    signed_in(client2, email="bob@example.com", name="Bob Jones")
    login(client, password="Wrong!Password#99")
    login(client2, email="bob@example.com", password="Wrong!Password#99")
    login(client2, email="bob@example.com", password="Wrong!Password#99")
    a = client.get(f"{B}/users/me/activity").json()
    b = client2.get(f"{B}/users/me/activity").json()
    assert len(a["failed_logins"]) == 1 and len(b["failed_logins"]) == 2
    assert len(a["successful_logins"]) == 1
    assert set(a["failed_logins"][0]) == {"event_type", "ip_address", "created_at"}


def test_activity_requires_authentication(client):
    assert client.get(f"{B}/users/me/activity").status_code == 401


def test_activity_is_capped_at_ten(client):
    signed_in(client)
    for _ in range(4):
        login(client)
    assert len(client.get(f"{B}/users/me/activity").json()["successful_logins"]) == 5
