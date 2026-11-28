from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.events import EventType
from app.database.base import utcnow
from app.models import AccountStatus, Role, User, UserSession
from app.repositories import sessions, users
from app.services import audit_service

LAST_ADMIN = ApiError(409, "LAST_ADMIN", "At least one active administrator must remain.")


def _target(db: Session, user_id: int) -> User:
    u = users.get_by_id(db, user_id)
    if u is None:
        raise ApiError(404, "NOT_FOUND", "User not found.")
    return u


def _would_remove_last_admin(db: Session, target: User) -> bool:
    if target.role != Role.ADMIN.value or target.account_status != AccountStatus.ACTIVE.value:
        return False
    return not [i for i in users.active_admin_ids_locked(db) if i != target.id]


def _keep(actor_sess: UserSession, actor: User, target: User) -> int:
    return actor_sess.id if actor.id == target.id else 0  # never sign the acting admin out of their own session


def set_role(db: Session, actor_sess: UserSession, actor: User, user_id: int, new_role: str, ip: str) -> User:
    target = _target(db, user_id)
    if target.role == new_role:
        return target
    if new_role != Role.ADMIN.value and _would_remove_last_admin(db, target):
        raise LAST_ADMIN
    old = target.role
    target.role = new_role
    # Privileges changed: the target must re-authenticate.
    revoked = sessions.revoke_others(db, target.id, _keep(actor_sess, actor, target), utcnow())
    audit_service.record(db, EventType.ROLE_CHANGED, user_id=actor.id, ip=ip,
                         metadata={"target_user_id": target.id, "from": old, "to": new_role, "sessions_revoked": revoked})
    db.commit()
    return target


def set_status(db: Session, actor_sess: UserSession, actor: User, user_id: int, new_status: str,
               reason: str | None, ip: str) -> User:
    target = _target(db, user_id)
    if target.account_status == new_status:
        return target
    if new_status == AccountStatus.SUSPENDED.value:
        if target.id == actor.id:
            raise ApiError(400, "CANNOT_SUSPEND_SELF", "You cannot suspend your own account.")
        if _would_remove_last_admin(db, target):
            raise LAST_ADMIN
    target.account_status = new_status
    meta = {"target_user_id": target.id, "reason": reason}
    if new_status == AccountStatus.SUSPENDED.value:
        meta["sessions_revoked"] = sessions.revoke_all_for_user(db, target.id, utcnow())
        event = EventType.ACCOUNT_SUSPENDED
    else:
        event = EventType.ACCOUNT_REACTIVATED
    audit_service.record(db, event, user_id=actor.id, ip=ip, metadata=meta)
    db.commit()
    return target


def revoke_user_sessions(db: Session, actor_sess: UserSession, actor: User, user_id: int, ip: str) -> int:
    target = _target(db, user_id)
    n = sessions.revoke_others(db, target.id, _keep(actor_sess, actor, target), utcnow())
    audit_service.record(db, EventType.SESSION_REVOKED, user_id=actor.id, ip=ip,
                         metadata={"target_user_id": target.id, "count": n, "scope": "all", "by": "admin"})
    db.commit()
    return n
