"""Mutation check: proves the security tests can actually fail.

Each mutation deliberately breaks ONE security property in a throw-away copy of the code, then runs the test
suite. A mutation is "caught" if at least one test fails. A "survivor" means a security property has no test.

Usage (from backend/):  python -m tools.mutation_check [--jobs 4] [--only NAME_SUBSTRING]
The real source tree is never modified."""
import argparse
import concurrent.futures as cf
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent

# (name, file relative to backend/, [(old, new), ...])
M = [
    ("CSRF token check disabled", "app/middleware/csrf.py", [("if cookie and request.url.path not in TOKEN_EXEMPT:", "if False:")]),
    ("Origin allowlist disabled", "app/middleware/csrf.py", [("if origin is not None and origin not in get_settings().cors_origin_list:", "if False:")]),
    ("CSRF token not bound to session", "app/security/csrf.py", [('b"csrf:" + session_cookie.encode()', 'b"csrf:"')]),
    ("Permission check bypassed", "app/api/deps.py", [("if not has_permission(user.role, permission):", "if False:")]),
    ("Suspended users keep access", "app/api/deps.py", [("if not session_service.is_user_active(found[1]):", "if False:")]),
    ("Last-admin protection removed", "app/services/admin_service.py", [("return not [i for i in users.active_admin_ids_locked(db) if i != target.id]", "return False")]),
    ("Admin can suspend self", "app/services/admin_service.py", [("if target.id == actor.id:", "if False:")]),
    ("Role change keeps target sessions", "app/services/admin_service.py", [("revoked = sessions.revoke_others(db, target.id, _keep(actor_sess, actor, target), utcnow())", "revoked = 0")]),
    ("Passwords stored in plaintext", "app/security/passwords.py", [("    return _hasher.hash(password)", "    return password")]),
    ("Password minimum length lowered", "app/security/passwords.py", [("MIN_LEN, MAX_LEN = 12, 128", "MIN_LEN, MAX_LEN = 6, 128")]),
    ("Wrong password accepted", "app/services/auth_service.py", [("ok = passwords.verify_password(user.password_hash, password)", "ok = True")]),
    ("Unknown email gets a distinct error", "app/services/auth_service.py", [("        passwords.verify_dummy(password)  # equalise timing\n        ok = False", "        raise ApiError(404, 'NO_SUCH_USER', 'No such user.')")]),
    ("Non-email identifiers persisted", "app/services/auth_service.py", [('return email if "@" in email and len(email) <= 254 else "[invalid-identifier]"', "return email")]),
    ("Logout does not revoke session", "app/services/auth_service.py", [("    session_service.revoke(db, sess)\n    audit_service.record(db, EventType.LOGOUT", "    audit_service.record(db, EventType.LOGOUT")]),
    ("Reset keeps old sessions", "app/services/auth_service.py", [("revoked = sessions.revoke_all_for_user(db, user.id, now)", "revoked = 0")]),
    ("Reset token expiry ignored", "app/services/auth_service.py", [(" or tok.expires_at <= now", "")]),
    ("Reset tokens stored raw", "app/services/auth_service.py", [("token_hash=hash_token(raw)", "token_hash=raw"), ("reset_tokens.get_by_hash(db, hash_token(raw_token))", "reset_tokens.get_by_hash(db, raw_token)")]),
    ("Reset token reusable", "app/repositories/reset_tokens.py", [("return res.rowcount == 1", "return True")]),
    ("Session idle expiry removed", "app/services/session_service.py", [(" or sess.expires_at <= now", "")]),
    ("Session absolute cap removed", "app/services/session_service.py", [(" or now >= _hard_limit(sess)", "")]),
    ("Revoked sessions still accepted", "app/services/session_service.py", [("sess is None or sess.revoked_at is not None or", "sess is None or")]),
    ("Session tokens stored raw", "app/services/session_service.py", [("session_token_hash=hash_token(raw)", "session_token_hash=raw"), ("sessions.get_by_hash(db, hash_token(raw))", "sessions.get_by_hash(db, raw)")]),
    ("Password change does not rotate session", "app/services/session_service.py", [("    old.revoked_at = now", "    pass")]),
    ("Login throttling disabled", "app/services/throttle_service.py", [("    if wait > 0:", "    if False:")]),
    ("Session cookie not HttpOnly", "app/api/deps.py", [("httponly=True", "httponly=False")]),
    ("SameSite protection dropped", "app/api/deps.py", [('samesite="lax"', 'samesite="none"')]),
    ("Cookie never Secure", "app/api/deps.py", [("secure=s.is_production", "secure=False")]),
    ("Session IDOR (no ownership check)", "app/repositories/sessions.py", [("UserSession.id == session_id, UserSession.user_id == user_id", "UserSession.id == session_id")]),
    ("Profile mass-assignment allowed", "app/schemas/users.py", [('    # Only these fields are editable. extra="forbid" rejects role, email, account_status, password_hash, ...\n    model_config = ConfigDict(extra="forbid")', '    model_config = ConfigDict(extra="ignore")')]),
    ("Client may choose a role at registration", "app/schemas/auth.py", [('    model_config = ConfigDict(extra="forbid")\n\n\nclass RegisterRequest', '    model_config = ConfigDict(extra="ignore")\n\n\nclass RegisterRequest')]),
    ("LIKE wildcards not escaped", "app/repositories/users.py", [('    return s.replace("\\\\", "\\\\\\\\").replace("%", "\\\\%").replace("_", "\\\\_")', "    return s")]),
    ("Audit DB guard removed", "app/models/audit_log.py", [("install_on_create(AuditLog.__table__)", "pass")]),
    ("Audit ORM guard removed", "app/models/audit_log.py", [('    raise AuditImmutableError("audit_logs is append-only")\n\n\ninstall', "    return\n\n\ninstall")]),
    ("Audit metadata allow-list removed", "app/services/audit_service.py", [("    if unknown:", "    if False:")]),
    ("nosniff header removed", "app/middleware/security_headers.py", [('        "X-Content-Type-Options": "nosniff",\n', "")]),
    ("API CSP removed", "app/middleware/security_headers.py", [("    if not path.startswith(DOC_PATHS):", "    if False:")]),
    ("Rate limiting disabled", "app/middleware/rate_limit.py", [("or not get_settings().rate_limit_enabled:", "or True:")]),
    ("Request size limit removed", "app/middleware/limits.py", [("elif int(length) > self.max_body:", "elif False:")]),
    ("CSV formula injection unguarded", "app/services/export_service.py", [("    return \"'\" + s if s.startswith(_FORMULA_PREFIXES) else s", "    return s")]),
    ("Production config check weakened", "app/core/config.py", [("if is_placeholder or len(self.secret_key) < 32:", "if False:")]),
    ("CORS opened to every origin", "main.py", [("allow_origins=s.cors_origin_list", 'allow_origins=["*"]')]),
    ("Host header check removed", "main.py", [("    app.add_middleware(TrustedHostMiddleware, allowed_hosts=s.allowed_host_list)\n", "")]),
    ("Error details leaked in 500s", "app/core/errors.py", [('"reference": rid}}', '"reference": rid, "detail": str(exc)}}')]),
    ("Validation errors echo the input", "app/core/errors.py", [('"message": str(e["msg"]).removeprefix("Value error, ")}', '"message": str(e["msg"]) + str(e.get("input"))}')]),
]


def run_one(item):
    name, rel, edits = item
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp)
        shutil.copytree(BACKEND, dst / "backend", ignore=shutil.ignore_patterns("__pycache__", "*.db", ".pytest_cache", ".venv"))
        if (ROOT / "docs").exists():
            shutil.copytree(ROOT / "docs", dst / "docs")
        target = dst / "backend" / rel
        src = target.read_text(encoding="utf-8")
        for old, new in edits:
            if old not in src:
                return name, "BAD MUTATION (pattern not found: fix tools/mutation_check.py)", ""
            src = src.replace(old, new, 1)
        target.write_text(src, encoding="utf-8")
        p = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--no-header"],
                           cwd=dst / "backend", capture_output=True, text=True)
        out = p.stdout + p.stderr
        if p.returncode == 0:
            return name, "SURVIVED", ""
        failed = next((l for l in out.splitlines() if l.startswith("FAILED") or " ERROR " in l), "tests failed")
        return name, "caught", failed.replace("FAILED ", "").split(" - ")[0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    items = [m for m in M if args.only.lower() in m[0].lower()]
    with cf.ThreadPoolExecutor(args.jobs) as ex:
        results = list(ex.map(run_one, items))
    width = max(len(r[0]) for r in results)
    for name, status, by in results:
        print(f"{status:9} {name:<{width}}  {by}")
    caught = sum(r[1] == "caught" for r in results)
    print(f"\n{caught}/{len(results)} mutations caught")
    return 0 if caught == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
