import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.database.session import get_db, make_engine
from app.services import email_simulator
from main import app

PW = "Str0ng!Passphrase#1"


TEST_DB = os.environ.get("TEST_DATABASE_URL")          # e.g. postgresql+psycopg://user:pw@host/db  (default: in-memory SQLite)
ON_POSTGRES = bool(TEST_DB and TEST_DB.startswith("postgresql"))
sqlite_only = pytest.mark.skipif(ON_POSTGRES, reason="SQLite-specific behaviour")
postgres_only = pytest.mark.skipif(not ON_POSTGRES, reason="needs TEST_DATABASE_URL pointing at PostgreSQL")


@pytest.fixture
def engine():
    if ON_POSTGRES:
        e = make_engine(TEST_DB)
        Base.metadata.drop_all(e)
        Base.metadata.create_all(e)  # also installs the audit-log triggers via the table's DDL events
        yield e
        e.dispose()
        return
    e = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(e)
    yield e


@pytest.fixture
def db(engine):
    s = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    yield s
    s.close()


@pytest.fixture
def client(engine):
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _get_db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_db
    email_simulator.outbox.clear()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client2(client):
    """A second browser (separate cookie jar) talking to the same app and database."""
    with TestClient(app) as c:
        yield c


def register(client, email="alice@example.com", name="Alice Smith", password=PW, **extra):
    return client.post("/api/v1/auth/register", json={
        "full_name": name, "email": email, "password": password, "confirm_password": password, **extra})


def login(client, email="alice@example.com", password=PW):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    if r.status_code == 200:  # like the SPA: keep the CSRF token and send it on every request
        client.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    return r


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    from app.middleware.rate_limit import limiter
    limiter.reset()
    yield
