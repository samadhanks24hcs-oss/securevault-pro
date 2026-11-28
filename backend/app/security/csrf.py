"""CSRF token = HMAC(secret_key, session cookie value).
Bound to one session (a token from another session is useless), stateless, and rotates with the
session. The browser can't read the HttpOnly cookie, so the SPA gets the token from the JSON body of
login and GET /auth/session and keeps it in memory (never localStorage). A cross-site attacker can
neither read those responses (CORS allowlist) nor compute the HMAC."""
import hashlib
import hmac

from app.core.config import get_settings


def make_token(session_cookie: str) -> str:
    key = get_settings().secret_key.encode()
    return hmac.new(key, b"csrf:" + session_cookie.encode(), hashlib.sha256).hexdigest()


def verify_token(session_cookie: str, supplied: str) -> bool:
    return bool(supplied) and hmac.compare_digest(make_token(session_cookie), supplied)
