from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.errors import ApiError
from app.core.events import CATALOGUE, SECURITY_EVENT_TYPES, EventType
from app.database.base import utcnow
from app.database.session import get_db
from app.repositories import audit as audit_repo
from app.repositories import stats, users
from app.schemas.admin import (ActivitySeries, AdminUserDetail, EventCount, EventInfo, AdminUserOut, AuditLogOut, AuditPage, Overview, RepeatedFailure,
                               RoleChange, SecurityEventsPage, StatusChange, UserPage)
from app.schemas.users import RevokedCount
from app.security.permissions import Permission
from app.services import admin_service, audit_service, export_service

# Router-level dependency = deny by default: every route below needs an admin-capable session first,
# then its own specific permission.
router = APIRouter(prefix="/admin", tags=["admin"],
                   dependencies=[Depends(require_permission(Permission.ADMIN_DASHBOARD))])

SortField = Literal["id", "full_name", "email", "role", "account_status", "created_at", "last_login"]


@router.get("/overview", response_model=Overview)
def overview(_=Depends(require_permission(Permission.ADMIN_DASHBOARD)), db: Session = Depends(get_db)):
    return stats.overview(db, utcnow())


@router.get("/activity", response_model=ActivitySeries)
def activity(days: int = Query(7, ge=1, le=30), _=Depends(require_permission(Permission.ADMIN_DASHBOARD)),
             db: Session = Depends(get_db)):
    now = utcnow()
    return ActivitySeries(days=stats.daily_series(db, now, days),
                          events=[EventCount(event_type=t, count=c) for t, c in stats.event_breakdown(db, now, days)])


@router.get("/users", response_model=UserPage)
def list_users(q: str | None = Query(None, max_length=100), role: Literal["ADMIN", "USER"] | None = None,
               status: Literal["ACTIVE", "SUSPENDED"] | None = None, sort_by: SortField = "created_at",
               order: Literal["asc", "desc"] = "desc", page: int = Query(1, ge=1, le=100000),
               page_size: int = Query(20, ge=1, le=100), _=Depends(require_permission(Permission.USERS_READ)),
               db: Session = Depends(get_db)):
    items, total = users.search(db, q=q, role=role, status=status, sort_by=sort_by, order=order,
                                page=page, page_size=page_size)
    return UserPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/users/{user_id}", response_model=AdminUserDetail)
def user_detail(user_id: int, _=Depends(require_permission(Permission.USERS_READ)), db: Session = Depends(get_db)):
    u = users.get_by_id(db, user_id)
    if u is None:
        raise ApiError(404, "NOT_FOUND", "User not found.")
    sessions_n, failed = stats.user_extras(db, u, utcnow())
    return AdminUserDetail.model_validate({**AdminUserOut.model_validate(u).model_dump(),
                                           "active_sessions": sessions_n, "failed_logins_24h": failed})


@router.patch("/users/{user_id}/role", response_model=AdminUserOut)
def change_role(user_id: int, body: RoleChange, request: Request,
                current=Depends(require_permission(Permission.USERS_UPDATE_ROLE)), db: Session = Depends(get_db)):
    sess, actor = current
    return admin_service.set_role(db, sess, actor, user_id, body.role, client_ip(request))


@router.patch("/users/{user_id}/status", response_model=AdminUserOut)
def change_status(user_id: int, body: StatusChange, request: Request,
                  current=Depends(require_permission(Permission.USERS_UPDATE_STATUS)),
                  db: Session = Depends(get_db)):
    sess, actor = current
    return admin_service.set_status(db, sess, actor, user_id, body.status, body.reason, client_ip(request))


@router.delete("/users/{user_id}/sessions", response_model=RevokedCount)
def revoke_sessions(user_id: int, request: Request,
                    current=Depends(require_permission(Permission.USERS_REVOKE_SESSIONS)),
                    db: Session = Depends(get_db)):
    sess, actor = current
    return RevokedCount(revoked=admin_service.revoke_user_sessions(db, sess, actor, user_id, client_ip(request)))


def _page(rows) -> list[AuditLogOut]:
    return [AuditLogOut(id=a.id, user_id=a.user_id, user_email=email, event_type=a.event_type,
                        ip_address=a.ip_address, metadata=a.event_metadata, created_at=a.created_at)
            for a, email in rows]


_EVENT_TYPE = Literal[tuple(e.value for e in EventType)]  # type: ignore[valid-type]


@router.get("/audit-logs", response_model=AuditPage)
def audit_logs(event_type: _EVENT_TYPE | None = None, user_id: int | None = None,
               q: str | None = Query(None, max_length=100), date_from: datetime | None = None,
               date_to: datetime | None = None, page: int = Query(1, ge=1, le=100000),
               page_size: int = Query(25, ge=1, le=100), _=Depends(require_permission(Permission.AUDIT_READ)),
               db: Session = Depends(get_db)):
    rows, total = audit_repo.query(db, event_type=event_type, user_id=user_id, q=q, date_from=date_from,
                                   date_to=date_to, page=page, page_size=page_size)
    return AuditPage(items=_page(rows), total=total, page=page, page_size=page_size)


@router.get("/audit-logs/export")
def export_audit_logs(request: Request, event_type: _EVENT_TYPE | None = None, user_id: int | None = None,
                      q: str | None = Query(None, max_length=100), date_from: datetime | None = None,
                      date_to: datetime | None = None,
                      current=Depends(require_permission(Permission.AUDIT_EXPORT)), db: Session = Depends(get_db)):
    """CSV of the filtered audit log, capped at MAX_EXPORT_ROWS. The export itself is audited (after the CSV is
    built, so it never contains its own record)."""
    _, actor = current
    cap = export_service.MAX_EXPORT_ROWS
    rows, total = audit_repo.query(db, event_type=event_type, user_id=user_id, q=q, date_from=date_from,
                                   date_to=date_to, page=1, page_size=cap)
    truncated = total > len(rows)
    body = export_service.audit_csv(rows)
    audit_service.record(db, EventType.AUDIT_EXPORTED, user_id=actor.id, ip=client_ip(request),
                         metadata={"format": "csv", "rows": len(rows), "truncated": truncated})
    db.commit()
    stamp = utcnow().strftime("%Y%m%dT%H%M%SZ")
    return Response(body, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="audit-log-{stamp}.csv"', "Cache-Control": "no-store",
        "X-Export-Rows": str(len(rows)), "X-Export-Truncated": "true" if truncated else "false"})


@router.get("/event-types", response_model=list[EventInfo])
def event_types(_=Depends(require_permission(Permission.AUDIT_READ))):
    return [EventInfo(event_type=e.value, description=s.description, severity=s.severity,
                      security_relevant=s.security_relevant, metadata_keys=sorted(s.metadata), actor=s.actor)
            for e, s in CATALOGUE.items()]


@router.get("/security-events", response_model=SecurityEventsPage)
def security_events(event_type: _EVENT_TYPE | None = None, q: str | None = Query(None, max_length=100),
                    date_from: datetime | None = None, date_to: datetime | None = None,
                    page: int = Query(1, ge=1, le=100000), page_size: int = Query(25, ge=1, le=100),
                    _=Depends(require_permission(Permission.AUDIT_READ)), db: Session = Depends(get_db)):
    rows, total = audit_repo.query(db, event_types=[e.value for e in SECURITY_EVENT_TYPES], event_type=event_type,
                                   q=q, date_from=date_from, date_to=date_to, page=page, page_size=page_size)
    rep = [RepeatedFailure(email_identifier=e, count=c, last_seen=t) for e, c, t in stats.repeated_failures(db, utcnow())]
    return SecurityEventsPage(items=_page(rows), total=total, page=page, page_size=page_size, repeated_failures=rep)
