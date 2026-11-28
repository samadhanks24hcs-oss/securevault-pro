from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import COOKIE_PATH, SESSION_COOKIE, client_ip, get_current_session, set_session_cookie
from app.database.session import get_db
from app.schemas.auth import (AuthOut, ForgotPasswordRequest, LoginRequest, MessageOut, RegisterRequest,
                              ResetPasswordRequest, SessionInfo, UserOut)
from app.security.csrf import make_token
from app.services import auth_service, session_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    return auth_service.register(db, body, client_ip(request))


@router.post("/login", response_model=AuthOut)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    user, raw = auth_service.login(db, body.email, body.password, client_ip(request))
    set_session_cookie(response, raw)
    return AuthOut(user=user, csrf_token=make_token(raw))


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    # Idempotent: always clears the cookie, revokes the server-side session if it is valid.
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        found = session_service.validate(db, raw)
        if found:
            auth_service.logout(db, found[0], client_ip(request))
    response.delete_cookie(SESSION_COOKIE, path=COOKIE_PATH)


@router.post("/forgot-password", response_model=MessageOut, status_code=202)
def forgot_password(body: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    auth_service.request_password_reset(db, body.email, client_ip(request))
    return MessageOut(message="If an account exists for that email, a reset link has been generated.")


@router.post("/reset-password", response_model=MessageOut)
def reset_password(body: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    auth_service.reset_password(db, body.token, body.new_password, client_ip(request))
    return MessageOut(message="Password updated. Please sign in with your new password.")


@router.get("/session", response_model=SessionInfo)
def session_info(request: Request, current=Depends(get_current_session)):
    sess, user = current
    return SessionInfo(user=user, session=sess, csrf_token=make_token(request.cookies[SESSION_COOKIE]))
