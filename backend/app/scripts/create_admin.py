"""Bootstrap the first administrator. There is deliberately no HTTP endpoint for this.
Usage (from backend/):  python -m app.scripts.create_admin --email you@example.com --name "Your Name"
The password is read with getpass (never a CLI argument, so it stays out of shell history)."""
import argparse
import getpass
import sys

from sqlalchemy.orm import Session

from app.core.events import EventType
from app.models import AccountStatus, Role, User
from app.repositories import users
from app.security import passwords
from app.services import audit_service


def create_admin(db: Session, name: str, email: str, password: str) -> User:
    email = email.strip().lower()
    problems = passwords.validate_password_policy(password, email=email, full_name=name)
    if problems:
        raise ValueError(" ".join(problems))
    if users.get_by_email(db, email):
        raise ValueError("An account with this email already exists.")
    user = users.add(db, User(full_name=name.strip(), email=email, password_hash=passwords.hash_password(password),
                              role=Role.ADMIN.value, account_status=AccountStatus.ACTIVE.value))
    audit_service.record(db, EventType.USER_REGISTERED, user_id=user.id, metadata={"role": "ADMIN", "via": "cli"})
    db.commit()
    return user


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", required=True)
    args = ap.parse_args()
    pw = getpass.getpass("Password: ")
    if pw != getpass.getpass("Confirm password: "):
        print("Passwords do not match.")
        return 1
    from app.database.session import SessionLocal
    with SessionLocal() as db:
        try:
            u = create_admin(db, args.name, args.email, pw)
        except ValueError as e:
            print(f"Error: {e}")
            return 1
    print(f"Administrator created: {u.email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
