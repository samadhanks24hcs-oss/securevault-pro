import csv
import io
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.events import CATALOGUE, SECURITY_EVENT_TYPES, EventType
from app.models import AuditImmutableError, AuditLog, User
from app.scripts import generate_event_docs
from app.security.passwords import hash_password
from app.services import audit_service, export_service
from tests.conftest import PW, login, register

B = "/api/v1"
BACKEND = Path(__file__).resolve().parents[1]


def make_admin(db, email="admin@example.com"):
    u = User(full_name="Ada Admin", email=email, password_hash=hash_password(PW), role="ADMIN")
    db.add(u); db.commit()
    return u


# ---------- catalogue ----------
def test_every_event_type_is_catalogued_with_complete_info():
    assert set(CATALOGUE) == set(EventType)
    for spec in CATALOGUE.values():
        assert spec.description and spec.actor and spec.severity in {"info", "notice", "warning", "critical"}


def test_security_event_list_comes_from_the_catalogue():
    assert set(SECURITY_EVENT_TYPES) == {e for e, s in CATALOGUE.items() if s.security_relevant}
    assert EventType.LOGIN_FAILED in SECURITY_EVENT_TYPES and EventType.LOGIN_SUCCESS not in SECURITY_EVENT_TYPES


def test_committed_event_docs_match_the_code():
    assert generate_event_docs.DOC.read_text(encoding="utf-8") == generate_event_docs.render(), \
        "run: python -m app.scripts.generate_event_docs"


def test_audit_rows_are_created_in_exactly_one_place():
    offenders = []
    for path in (BACKEND / "app").rglob("*.py"):
        if path.name in {"audit_service.py", "audit_log.py"}:
            continue
        if re.search(r"\bAuditLog\(", path.read_text(encoding="utf-8")):
            offenders.append(str(path.relative_to(BACKEND)))
    assert offenders == []


# ---------- recorder ----------
def test_recorder_rejects_undeclared_metadata_keys(db):
    with pytest.raises(ValueError, match="not in the catalogue"):
        audit_service.record(db, EventType.LOGIN_SUCCESS, metadata={"anything": 1})
    with pytest.raises(ValueError):
        audit_service.record(db, EventType.LOGIN_FAILED, metadata={"email": "a@b.co", "extra": "x"})


def test_recorder_refuses_secret_looking_keys_even_if_declared(db, monkeypatch):
    from dataclasses import replace
    monkeypatch.setitem(CATALOGUE, EventType.LOGOUT, replace(CATALOGUE[EventType.LOGOUT], metadata=frozenset({"password"})))
    with pytest.raises(ValueError, match="secret"):
        audit_service.record(db, EventType.LOGOUT, metadata={"password": "x"})


def test_recorder_rejects_complex_values_and_cleans_strings(db):
    with pytest.raises(TypeError):
        audit_service.record(db, EventType.LOGIN_FAILED, metadata={"email": {"nested": "no"}})
    audit_service.record(db, EventType.UNAUTHORIZED_ACCESS_ATTEMPT, user_id=None,
                         metadata={"method": "GET", "path": "/x\r\nFAKE LOG LINE" + "a" * 400, "required": "r", "role": "USER"})
    db.commit()
    meta = db.scalars(select(AuditLog)).one().event_metadata
    assert "\n" not in meta["path"] and "\r" not in meta["path"] and len(meta["path"]) == 255


# ---------- append-only ----------
@pytest.fixture
def one_event(db):
    audit_service.record(db, EventType.LOGIN_SUCCESS, ip="127.0.0.1"); db.commit()
    return db.scalars(select(AuditLog)).one()


def test_database_rejects_update_of_an_audit_row(db, one_event):
    with pytest.raises((DBAPIError, IntegrityError)):
        db.execute(text("UPDATE audit_logs SET event_type = 'LOGOUT'")); db.commit()
    db.rollback()
    with pytest.raises((DBAPIError, IntegrityError)):
        db.execute(text("UPDATE audit_logs SET metadata = '{}'")); db.commit()


def test_database_rejects_delete_of_an_audit_row(db, one_event):
    with pytest.raises((DBAPIError, IntegrityError)):
        db.execute(text("DELETE FROM audit_logs")); db.commit()
    db.rollback()
    assert db.scalar(select(AuditLog)) is not None


def test_orm_refuses_to_modify_or_delete_audit_rows(db, one_event):
    one_event.event_type = "LOGOUT"
    with pytest.raises(AuditImmutableError):
        db.flush()
    db.rollback()
    db.delete(db.scalars(select(AuditLog)).one())
    with pytest.raises(AuditImmutableError):
        db.flush()


def test_deleting_a_user_still_keeps_their_history(db):
    u = User(full_name="Temp User", email="t@example.com", password_hash="h"); db.add(u); db.commit()
    audit_service.record(db, EventType.LOGIN_SUCCESS, user_id=u.id); db.commit()
    db.delete(u); db.commit()
    row = db.scalars(select(AuditLog)).one()
    assert row.user_id is None and row.event_type == "LOGIN_SUCCESS"


def test_fk_set_null_is_the_only_permitted_change(db):
    u = User(full_name="Temp User", email="t@example.com", password_hash="h"); db.add(u); db.commit()
    audit_service.record(db, EventType.LOGIN_SUCCESS, user_id=u.id); db.commit()
    with pytest.raises((DBAPIError, IntegrityError)):  # nulling the user AND changing something else is refused
        db.execute(text("UPDATE audit_logs SET user_id = NULL, event_type = 'LOGOUT'")); db.commit()
    db.rollback()
    db.execute(text("UPDATE audit_logs SET user_id = NULL")); db.commit()  # the FK-style change is allowed


def test_migrations_install_the_same_guard(tmp_path):
    dbfile = tmp_path / "mig.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{dbfile}"}
    run = lambda *a: subprocess.run([sys.executable, "-m", "alembic", *a], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert run("upgrade", "head").returncode == 0
    con = sqlite3.connect(dbfile)
    con.execute("INSERT INTO audit_logs (event_type, created_at) VALUES ('LOGIN_SUCCESS', '2026-01-01 00:00:00')")
    con.commit()
    for sql in ("UPDATE audit_logs SET event_type='X'", "DELETE FROM audit_logs"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            con.execute(sql)
    con.close()
    assert run("downgrade", "0002").returncode == 0
    con = sqlite3.connect(dbfile)
    assert con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall() == []
    con.close()


# ---------- event-types endpoint ----------
def test_event_types_endpoint_exposes_the_catalogue_to_admins_only(client, client2, db):
    make_admin(db); login(client, email="admin@example.com")
    data = client.get(f"{B}/admin/event-types").json()
    assert {e["event_type"] for e in data} == {e.value for e in EventType}
    login_failed = next(e for e in data if e["event_type"] == "LOGIN_FAILED")
    assert login_failed["metadata_keys"] == ["email", "reason"] and login_failed["security_relevant"] is True
    register(client2); login(client2)
    assert client2.get(f"{B}/admin/event-types").status_code == 403


# ---------- export ----------
def parse(resp):
    assert resp.text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(resp.text.lstrip("\ufeff"))))


def test_export_is_csv_with_expected_columns_and_headers(client, db):
    make_admin(db); login(client, email="admin@example.com")
    login(client, email="admin@example.com", password="Wrong!Password#99")
    r = client.get(f"{B}/admin/audit-logs/export")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert re.fullmatch(r'attachment; filename="audit-log-\d{8}T\d{6}Z\.csv"', r.headers["content-disposition"])
    assert r.headers["cache-control"] == "no-store" and r.headers["x-export-truncated"] == "false"
    rows = parse(r)
    assert rows[0] == export_service.COLUMNS
    assert int(r.headers["x-export-rows"]) == len(rows) - 1
    assert {"LOGIN_SUCCESS", "LOGIN_FAILED"} <= {row[2] for row in rows[1:]}
    assert all(row[1].endswith("+00:00") for row in rows[1:])


def test_export_honours_filters(client, db):
    make_admin(db); login(client, email="admin@example.com")
    login(client, email="admin@example.com", password="Wrong!Password#99")
    rows = parse(client.get(f"{B}/admin/audit-logs/export", params={"event_type": "LOGIN_FAILED"}))
    assert [r[2] for r in rows[1:]] == ["LOGIN_FAILED"]
    assert client.get(f"{B}/admin/audit-logs/export", params={"event_type": "NOPE"}).status_code == 422


def test_export_is_itself_audited_and_excludes_its_own_record(client, db):
    make_admin(db); login(client, email="admin@example.com")
    first = parse(client.get(f"{B}/admin/audit-logs/export"))
    assert "AUDIT_EXPORTED" not in {r[2] for r in first[1:]}
    ev = db.scalars(select(AuditLog).where(AuditLog.event_type == "AUDIT_EXPORTED")).one()
    assert ev.event_metadata == {"format": "csv", "rows": len(first) - 1, "truncated": False}
    second = parse(client.get(f"{B}/admin/audit-logs/export"))
    assert "AUDIT_EXPORTED" in {r[2] for r in second[1:]}  # later exports show earlier ones


def test_export_row_cap_is_reported(client, db, monkeypatch):
    make_admin(db); login(client, email="admin@example.com")
    for _ in range(3):
        login(client, email="admin@example.com")
    monkeypatch.setattr(export_service, "MAX_EXPORT_ROWS", 2)
    r = client.get(f"{B}/admin/audit-logs/export")
    assert r.headers["x-export-rows"] == "2" and r.headers["x-export-truncated"] == "true"
    assert len(parse(r)) == 3


def test_export_requires_the_export_permission(client, client2, db):
    assert client.get(f"{B}/admin/audit-logs/export").status_code == 401
    register(client2); login(client2)
    r = client2.get(f"{B}/admin/audit-logs/export")
    assert r.status_code == 403
    # Stopped by the router-wide admin gate first; the export permission is a second, independent layer.
    assert db.scalars(select(AuditLog).where(AuditLog.event_type == "UNAUTHORIZED_ACCESS_ATTEMPT")).one().event_metadata["required"] == "admin:dashboard"
    from app.security.permissions import ROLE_PERMISSIONS, Permission
    assert Permission.AUDIT_EXPORT in ROLE_PERMISSIONS["ADMIN"] and Permission.AUDIT_EXPORT not in ROLE_PERMISSIONS["USER"]


@pytest.mark.parametrize("raw", ["=SUM(1+1)", "+1+1", "-2+3", "@cmd", "\tTAB", "\rCR"])
def test_csv_cells_cannot_start_a_formula(raw):
    assert export_service.csv_safe(raw) == "'" + raw


def test_csv_safe_leaves_normal_values_and_none_alone():
    assert export_service.csv_safe("alice@example.com") == "alice@example.com"
    assert export_service.csv_safe(None) == "" and export_service.csv_safe(42) == "42"


# ---------- API contract ----------
def test_committed_openapi_schema_matches_the_code():
    from app.scripts import export_openapi
    assert export_openapi.DOC.read_text(encoding="utf-8") == export_openapi.render(), \
        "run: python -m app.scripts.export_openapi"
