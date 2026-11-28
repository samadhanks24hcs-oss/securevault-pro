from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User

SORTABLE = {"id": User.id, "full_name": User.full_name, "email": User.email, "role": User.role,
            "account_status": User.account_status, "created_at": User.created_at, "last_login": User.last_login}


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def get_by_id(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def add(db: Session, user: User) -> User:
    db.add(user)
    db.flush()
    return user


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search(db: Session, *, q: str | None, role: str | None, status: str | None, sort_by: str, order: str,
           page: int, page_size: int) -> tuple[list[User], int]:
    stmt = select(User)
    if q:
        like = f"%{_escape_like(q.strip().lower())}%"  # user input can't act as LIKE wildcards
        stmt = stmt.where(func.lower(User.full_name).like(like, escape="\\") |
                          func.lower(User.email).like(like, escape="\\"))
    if role:
        stmt = stmt.where(User.role == role)
    if status:
        stmt = stmt.where(User.account_status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    col = SORTABLE[sort_by]  # whitelist: sort_by is validated before reaching here
    stmt = stmt.order_by(col.desc() if order == "desc" else col.asc(), User.id.asc())
    return list(db.scalars(stmt.offset((page - 1) * page_size).limit(page_size))), total


def active_admin_ids_locked(db: Session) -> list[int]:
    """FOR UPDATE serialises concurrent admin changes on PostgreSQL (no-op on SQLite, which serialises writes)."""
    return list(db.scalars(select(User.id).where(User.role == "ADMIN", User.account_status == "ACTIVE")
                           .with_for_update()))
