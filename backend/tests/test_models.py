from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.database.session import make_engine
from app.models import AuditLog, User, UserSession


@pytest.fixture
def db():
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()


def mk(email="a@x.com", **kw):
    return User(full_name="A", email=email, password_hash="h", **kw)


def test_defaults(db):
    u = mk(); db.add(u); db.commit()
    assert u.role == "USER" and u.account_status == "ACTIVE"
    assert u.created_at.tzinfo is not None


def test_duplicate_email_rejected(db):
    db.add(mk()); db.commit()
    db.add(mk())
    with pytest.raises(IntegrityError):
        db.commit()


def test_invalid_role_rejected(db):
    db.add(mk(role="ROOT"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_session_cascade_and_audit_set_null(db):
    u = mk(); db.add(u); db.commit()
    now = datetime.now(timezone.utc)
    db.add(UserSession(user_id=u.id, session_token_hash="t" * 64, expires_at=now + timedelta(hours=1)))
    db.add(AuditLog(user_id=u.id, event_type="LOGIN_SUCCESS", event_metadata={"k": 1}))
    db.commit()
    db.delete(u); db.commit()
    assert db.scalars(select(UserSession)).all() == []
    log = db.scalars(select(AuditLog)).one()
    assert log.user_id is None and log.event_metadata == {"k": 1}


def test_naive_datetime_rejected(db):
    u = mk(); db.add(u); db.commit()
    db.add(UserSession(user_id=u.id, session_token_hash="n" * 64, expires_at=datetime.now()))
    with pytest.raises(Exception):
        db.commit()
