from datetime import timedelta

from sqlalchemy import select

from app.database.base import utcnow
from app.models import LoginAttempt, User
from app.security.passwords import hash_password
from tests.conftest import PW, login

B = "/api/v1"


def admin_client(client, db):
    db.add(User(full_name="Ada Admin", email="admin@example.com", password_hash=hash_password(PW), role="ADMIN"))
    db.commit()
    assert login(client, email="admin@example.com").status_code == 200


def test_series_is_zero_filled_and_bucketed_by_day(client, db):
    admin_client(client, db)
    login(client, email="admin@example.com", password="Wrong!Password#99")
    r = client.get(f"{B}/admin/activity", params={"days": 7}).json()
    assert len(r["days"]) == 7 and r["days"][-1]["date"] == utcnow().date().isoformat()
    assert r["days"][-1]["successful_logins"] == 1 and r["days"][-1]["failed_logins"] == 1
    assert r["days"][-1]["registrations"] == 1  # the admin row itself
    assert all(d["failed_logins"] == 0 for d in r["days"][:-1])
    # move one attempt two days back: it must land in that day's bucket
    a = db.scalars(select(LoginAttempt).where(LoginAttempt.success.is_(False))).first()
    a.created_at = utcnow() - timedelta(days=2); db.commit()
    r = client.get(f"{B}/admin/activity", params={"days": 7}).json()
    assert r["days"][-3]["failed_logins"] == 1 and r["days"][-1]["failed_logins"] == 0


def test_event_breakdown_counts_audit_events(client, db):
    admin_client(client, db)
    for _ in range(2):
        login(client, email="admin@example.com", password="Wrong!Password#99")
    ev = {e["event_type"]: e["count"] for e in client.get(f"{B}/admin/activity").json()["events"]}
    assert ev["LOGIN_FAILED"] == 2 and ev["LOGIN_SUCCESS"] == 1


def test_activity_validates_days_and_requires_admin(client, client2, db):
    admin_client(client, db)
    assert client.get(f"{B}/admin/activity", params={"days": 0}).status_code == 422
    assert client.get(f"{B}/admin/activity", params={"days": 31}).status_code == 422
    from tests.conftest import register
    register(client2, email="bob@example.com", name="Bob Jones"); login(client2, email="bob@example.com")
    assert client2.get(f"{B}/admin/activity").status_code == 403
