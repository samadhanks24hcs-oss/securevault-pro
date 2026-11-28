"""PostgreSQL-only tests: real concurrency and database-specific guarantees that SQLite cannot demonstrate.
Run with:  TEST_DATABASE_URL=postgresql+psycopg://user:pw@host/db pytest tests/test_postgres.py"""
import os
import subprocess
import sys
import threading
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.core.errors import ApiError
from app.database.base import utcnow
from app.models import AuditLog, PasswordResetToken, User
from app.repositories import reset_tokens
from app.schemas.auth import RegisterRequest
from app.security.passwords import hash_password
from app.services import admin_service, audit_service, auth_service
from tests.conftest import PW, TEST_DB, postgres_only

pytestmark = postgres_only
BACKEND = Path(__file__).resolve().parents[1]


def run_in_threads(fns):
    """Runs callables truly in parallel (barrier-aligned) and returns their results or exceptions."""
    barrier, out = threading.Barrier(len(fns)), [None] * len(fns)

    def wrap(i, fn):
        barrier.wait()
        try:
            out[i] = fn()
        except Exception as e:  # noqa: BLE001
            out[i] = e

    ts = [threading.Thread(target=wrap, args=(i, f)) for i, f in enumerate(fns)]
    [t.start() for t in ts]; [t.join(30) for t in ts]
    return out


@pytest.fixture
def Session(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


def mk(db, email, role="USER"):
    u = User(full_name="Test Person", email=email, password_hash=hash_password(PW), role=role)
    db.add(u); db.commit()
    return u


# ---------- real concurrency ----------
def test_two_admins_demoting_each_other_at_once_cannot_leave_zero_admins(Session, monkeypatch):
    with Session() as s:
        a, b = mk(s, "a@example.com", "ADMIN"), mk(s, "b@example.com", "ADMIN")
        ids = (a.id, b.id)
    real = audit_service.record
    def slow_record(*args, **kw):          # hold the row locks open so the two requests genuinely overlap
        import time; time.sleep(0.6); return real(*args, **kw)
    monkeypatch.setattr(admin_service.audit_service, "record", slow_record)

    def demote(actor_id, target_id):
        def go():
            with Session() as s:
                actor = s.get(User, actor_id)
                sess = type("S", (), {"id": 0})()
                return admin_service.set_role(s, sess, actor, target_id, "USER", "127.0.0.1").id
        return go

    results = run_in_threads([demote(ids[0], ids[1]), demote(ids[1], ids[0])])
    failures = [r for r in results if isinstance(r, ApiError)]
    assert len(failures) == 1 and failures[0].code == "LAST_ADMIN", results
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(User).where(User.role == "ADMIN", User.account_status == "ACTIVE")) == 1


def test_only_one_of_many_simultaneous_reset_attempts_can_consume_a_token(Session):
    with Session() as s:
        u = mk(s, "r@example.com"); now = utcnow()
        t = reset_tokens.add(s, PasswordResetToken(user_id=u.id, token_hash="q" * 64, created_at=now, expires_at=now + timedelta(minutes=15)))
        s.commit(); tid = t.id

    def attempt():
        with Session() as s:
            won = reset_tokens.consume(s, tid, utcnow()); s.commit()
            return won

    results = run_in_threads([attempt] * 8)
    assert results.count(True) == 1 and results.count(False) == 7, results


def test_simultaneous_registrations_of_one_email_create_exactly_one_account(Session):
    def attempt():
        with Session() as s:
            data = RegisterRequest(full_name="Race Runner", email="race@example.com", password=PW, confirm_password=PW)
            return auth_service.register(s, data, "127.0.0.1").id

    results = run_in_threads([attempt] * 6)
    ok = [r for r in results if isinstance(r, int)]
    conflicts = [r for r in results if isinstance(r, ApiError) and r.code == "EMAIL_EXISTS"]
    assert len(ok) == 1 and len(conflicts) == 5, results
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(User)) == 1
        assert s.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.event_type == "USER_REGISTERED")) == 1


# ---------- PostgreSQL-specific audit protection ----------
def test_truncate_of_the_audit_log_is_blocked(db):
    audit_service.record(db, audit_service.EventType.LOGIN_SUCCESS); db.commit()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("TRUNCATE audit_logs")); db.commit()
    db.rollback()
    assert db.scalar(select(func.count()).select_from(AuditLog)) == 1


def test_migrations_install_and_remove_the_guard_on_a_fresh_postgres_database():
    admin_url = make_url(TEST_DB)
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    name = "sv_migration_test"
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {name}")); c.execute(text(f"CREATE DATABASE {name}"))
    url = admin_url.set(database=name).render_as_string(hide_password=False)
    env = {**os.environ, "DATABASE_URL": url}
    run = lambda *a: subprocess.run([sys.executable, "-m", "alembic", *a], cwd=BACKEND, env=env, capture_output=True, text=True)
    try:
        up = run("upgrade", "head"); assert up.returncode == 0, up.stderr[-800:]
        eng = create_engine(url)
        with eng.begin() as c:
            c.execute(text("INSERT INTO users (full_name,email,password_hash,role,account_status,created_at,updated_at) "
                           "VALUES ('T U','t@example.com','h','USER','ACTIVE',now(),now())"))
            c.execute(text("INSERT INTO audit_logs (user_id,event_type,created_at) VALUES (1,'LOGIN_SUCCESS',now())"))
        for sql in ("UPDATE audit_logs SET event_type='X'", "DELETE FROM audit_logs", "TRUNCATE audit_logs"):
            with pytest.raises(DBAPIError, match="append-only"), eng.begin() as c:
                c.execute(text(sql))
        with eng.begin() as c:                                   # deleting the user keeps history (FK SET NULL is permitted)
            c.execute(text("DELETE FROM users WHERE id=1"))
            assert c.execute(text("SELECT user_id FROM audit_logs")).scalar() is None
        down = run("downgrade", "0002"); assert down.returncode == 0, down.stderr[-800:]
        with eng.begin() as c:
            assert c.execute(text("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'audit_logs%'")).scalar() == 0
            c.execute(text("DELETE FROM audit_logs"))            # allowed again once the guard is removed
        eng.dispose()
    finally:
        with admin.connect() as c:
            c.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))


def test_search_and_sort_behave_the_same_on_postgres(db):
    from app.repositories import users as repo
    for i, e in enumerate(["b@example.com", "a_c@example.com", "A%X@example.com"]):
        mk(db, e)
    items, total = repo.search(db, q="%", role=None, status=None, sort_by="email", order="asc", page=1, page_size=10)
    assert [u.email for u in items] == ["A%X@example.com"] and total == 1       # wildcard treated literally
    items, _ = repo.search(db, q="_", role=None, status=None, sort_by="email", order="asc", page=1, page_size=10)
    assert [u.email for u in items] == ["a_c@example.com"]
