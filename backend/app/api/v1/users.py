from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission, set_session_cookie
from app.database.session import get_db
from app.schemas.auth import UserOut
from app.core.events import EventType
from app.repositories import audit as audit_repo
from app.schemas.users import (ActivityItem, ActivityOut, ChangePasswordOut, ChangePasswordRequest, RevokedCount, SessionListItem,
                               UpdateProfileRequest)
from app.security.permissions import Permission
from app.security.csrf import make_token
from app.services import session_service, user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
def me(current=Depends(require_permission(Permission.PROFILE_READ))):
    return current[1]


@router.patch("/me", response_model=UserOut)
def update_me(body: UpdateProfileRequest, current=Depends(require_permission(Permission.PROFILE_UPDATE)),
              db: Session = Depends(get_db)):
    user = current[1]
    for field in body.model_fields_set:  # only fields the client actually sent
        setattr(user, field, getattr(body, field))
    db.commit()
    return user


@router.get("/me/activity", response_model=ActivityOut)
def my_activity(current=Depends(require_permission(Permission.ACTIVITY_READ_OWN)), db: Session = Depends(get_db)):
    user = current[1]
    def items(event: EventType):
        return [ActivityItem(event_type=a.event_type, ip_address=a.ip_address, created_at=a.created_at)
                for a in audit_repo.recent_for_user(db, user.id, event.value)]
    return ActivityOut(successful_logins=items(EventType.LOGIN_SUCCESS), failed_logins=items(EventType.LOGIN_FAILED))


@router.post("/change-password", response_model=ChangePasswordOut)
def change_password(body: ChangePasswordRequest, request: Request, response: Response,
                    current=Depends(require_permission(Permission.PASSWORD_CHANGE)), db: Session = Depends(get_db)):
    sess, user = current
    raw = user_service.change_password(db, sess, user, body.current_password, body.new_password, client_ip(request))
    set_session_cookie(response, raw)  # rotated session
    return ChangePasswordOut(message="Password changed. Other devices were signed out.", csrf_token=make_token(raw))


@router.get("/me/sessions", response_model=list[SessionListItem])
def my_sessions(current=Depends(require_permission(Permission.SESSIONS_MANAGE_OWN)), db: Session = Depends(get_db)):
    sess, user = current
    return [SessionListItem(id=s.id, created_at=s.created_at, last_activity=s.last_activity,
                            expires_at=s.expires_at, is_current=s.id == sess.id)
            for s in session_service.list_active(db, user.id)]


@router.delete("/me/sessions/{session_id}", status_code=204)
def revoke_my_session(session_id: int, request: Request,
                      current=Depends(require_permission(Permission.SESSIONS_MANAGE_OWN)),
                      db: Session = Depends(get_db)):
    sess, user = current
    user_service.revoke_session(db, sess, user, session_id, client_ip(request))


@router.delete("/me/sessions", response_model=RevokedCount)
def revoke_my_other_sessions(request: Request, current=Depends(require_permission(Permission.SESSIONS_MANAGE_OWN)),
                             db: Session = Depends(get_db)):
    sess, user = current
    return RevokedCount(revoked=user_service.revoke_other_sessions(db, sess, user, client_ip(request)))
