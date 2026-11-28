"""Generates docs/api-documentation.md from the application's real routes, OpenAPI schema and dependencies.
Usage (from backend/):  python -m app.scripts.generate_api_docs     (a test fails if the committed file is stale)"""
import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[3] / "docs" / "api-documentation.md"
APP_DIR = Path(__file__).resolve().parents[1]
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def _walk(dependant):
    for d in dependant.dependencies:
        yield d
        yield from _walk(d)


def _access(route):
    """('public' | 'session', permission-or-None) read from the route's real dependency tree."""
    session, perms = False, []
    for d in _walk(route.dependant):
        name = getattr(d.call, "__qualname__", "")
        if name == "get_current_session":
            session = True
        if name == "require_permission.<locals>.dependency":
            cell = dict(zip(d.call.__code__.co_freevars, (c.cell_contents for c in d.call.__closure__)))
            perms.append(cell["permission"].value)
    return session or bool(perms), sorted(set(perms), key=lambda p: (p != "admin:dashboard", p))


def _type(s: dict, spec: dict) -> str:
    if "$ref" in s:
        return s["$ref"].split("/")[-1]
    if "anyOf" in s:
        parts = [_type(x, spec) for x in s["anyOf"]]
        return " or ".join(p for p in parts if p != "null") + (" (nullable)" if "null" in parts else "")
    t = s.get("type", "any")
    if t == "array":
        return f"array of {_type(s.get('items', {}), spec)}"
    if "enum" in s:
        return " / ".join(f"`{e}`" for e in s["enum"])
    extra = []
    for k, label in (("minLength", "min"), ("maxLength", "max"), ("minimum", "min"), ("maximum", "max")):
        if k in s:
            extra.append(f"{label} {s[k]}")
    if s.get("format"):
        extra.append(s["format"])
    return t + (f" ({', '.join(extra)})" if extra else "")


def _schema(s: dict, spec: dict) -> dict:
    return spec["components"]["schemas"][s["$ref"].split("/")[-1]] if "$ref" in s else s


def _fields(schema: dict, spec: dict) -> list[str]:
    schema = _schema(schema, spec)
    req = set(schema.get("required", []))
    return [f"| `{n}` | {_type(p, spec)} | {'yes' if n in req else 'no'} |" for n, p in schema.get("properties", {}).items()]


def _routes(app):
    """All API routes, flattened. Newer FastAPI wraps included routers in lazy objects; older versions list the routes directly."""
    from fastapi.routing import APIRoute
    out = []
    for r in app.routes:
        if hasattr(r, "effective_route_contexts"):
            out.extend(r.effective_route_contexts())
        elif isinstance(r, APIRoute):
            out.append(r)
    return [r for r in out if r.path.startswith("/api/v1")]


def _error_codes() -> list[tuple[int, str]]:
    found = set()
    for f in APP_DIR.rglob("*.py"):
        t = f.read_text(encoding="utf-8")
        for pat in (r'ApiError\(\s*(\d{3}),\s*"([A-Z_]+)"', r'_err\((\d{3}), "([A-Z_]+)"', r'_resp\((\d{3}), "([A-Z_]+)"'):
            found.update((int(a), b) for a, b in re.findall(pat, t))
        found.update((403, c) for c in re.findall(r'_deny\("([A-Z_]+)"', t))
    found.add((429, "RATE_LIMITED"))
    return sorted(found)


def render() -> str:
    from app.middleware.csrf import TOKEN_EXEMPT
    from app.core.config import Settings
    from main import create_app
    s = Settings(expose_docs=True)
    app = create_app(s)
    spec = app.openapi()
    out = ["# API documentation", "",
           "_Generated from the application's routes and OpenAPI schema by `python -m app.scripts.generate_api_docs`. "
           "Do not edit by hand. The machine-readable schema is `docs/openapi.json`; a running server also serves interactive "
           "Swagger UI at `/docs` in development (disabled in production)._", "",
           "## Conventions", "",
           "- **Base path:** `/api/v1`. All bodies are JSON (`Content-Type: application/json`); other types get `415`. Bodies are limited to "
           f"{s.max_body_bytes // 1024} KB (`413`); chunked uploads get `411`.",
           "- **Authentication:** an opaque, `HttpOnly` session cookie (`sv_session`, path `/api`) set by login. There are no bearer tokens.",
           "- **CSRF:** every `POST`/`PATCH`/`DELETE` made with a session cookie must send `X-CSRF-Token` (returned by login and "
           "`GET /auth/session`, rotated when the session is rotated). Pre-login endpoints that need no session are exempt: "
           + ", ".join(f"`{p.replace('/api/v1', '')}`" for p in sorted(TOKEN_EXEMPT)) + ". If an `Origin` header is sent it must be on the CORS allowlist.",
           "- **Authorization:** the *Access* column shows the permission each endpoint requires. Permissions are read from the code; "
           "roles map to permissions in `app/security/permissions.py`. Every `/admin` route additionally requires `admin:dashboard`.",
           "- **Errors:** always `{\"error\": {\"code\": \"...\", \"message\": \"...\", \"details\": [{\"field\", \"message\"}]?, \"reference\"?}}`. "
           "Validation errors never echo submitted values. `reference` (500s only) matches the `X-Request-ID` response header and the server log.",
           "- **Every response** carries `X-Request-ID` and the security headers; `/api` responses are `Cache-Control: no-store`.", ""]

    routes = _routes(app)
    if len(routes) < 20:
        raise RuntimeError(f"route discovery found only {len(routes)} routes; the generator needs updating")
    out += ["## Endpoint index", "", "| Method | Path | Access | CSRF token | Success |", "|---|---|---|---|---|"]
    detail = []
    for r in routes:
        for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
            needs_session, perms = _access(r)
            access = "public" if not needs_session else ("session" + (f" + `{'`, `'.join(perms)}`" if perms else ""))
            # Mirrors CSRFMiddleware: every unsafe request is checked whenever a session cookie is present, except pre-login endpoints.
            csrf = "not required (pre-login)" if r.path in TOKEN_EXEMPT else ("required" if m in UNSAFE else "no")
            op = spec["paths"][r.path][m.lower()]
            ok = next((c for c in op["responses"] if c.startswith("2")), "200")
            out.append(f"| {m} | `{r.path.replace('/api/v1', '')}` | {access} | {csrf} | {ok} |")
            d = [f"### `{m} {r.path.replace('/api/v1', '')}`", "", op.get("summary", "").replace("_", " ").capitalize() + ".", ""]
            doc = (r.endpoint.__doc__ or "").strip().split("\n\n")[0].replace("\n", " ")
            if doc:
                d += [doc, ""]
            d += [f"**Access:** {access}.  **CSRF token:** {csrf}.", ""]
            q = [p for p in op.get("parameters", []) if p["in"] == "query"]
            pth = [p for p in op.get("parameters", []) if p["in"] == "path"]
            if pth:
                d += ["Path parameters: " + ", ".join(f"`{p['name']}` ({_type(p['schema'], spec)})" for p in pth), ""]
            if q:
                d += ["| Query parameter | Type | Required |", "|---|---|---|"] + [f"| `{p['name']}` | {_type(p['schema'], spec)} | {'yes' if p.get('required') else 'no'} |" for p in q] + [""]
            if "requestBody" in op:
                d += ["| Body field | Type | Required |", "|---|---|---|"] + _fields(op["requestBody"]["content"]["application/json"]["schema"], spec) + [""]
            okc = op["responses"].get(ok, {})
            sch = okc.get("content", {}).get("application/json", {}).get("schema")
            if sch and ("$ref" in sch or sch.get("type") == "array"):
                target = sch.get("items", sch)
                d += [f"**{ok} response:** `{_type(sch, spec)}`", "", "| Field | Type | Always present |", "|---|---|---|"] + _fields(target, spec) + [""]
            elif ok == "204":
                d += ["**204 response:** no body.", ""]
            elif r.path.endswith("/export"):
                d += ["**200 response:** `text/csv` (UTF-8 with BOM) attachment; headers `Content-Disposition`, `X-Export-Rows`, `X-Export-Truncated`.", ""]
            detail.append("\n".join(d))
    out += ["", "## Endpoints", ""] + detail

    out += ["## Rate limits", "", "Per client IP, in addition to the per-account login throttling. Exceeding a limit returns `429` `RATE_LIMITED` with `Retry-After`.", "",
            "| Scope | Limit |", "|---|---|",
            f"| All `/api` requests | {s.rate_limit_global_per_minute} per minute |", f"| `POST /auth/register` | {s.rate_limit_register_per_hour} per hour |",
            f"| `POST /auth/forgot-password` | {s.rate_limit_forgot_per_hour} per hour |", f"| `POST /auth/reset-password` | {s.rate_limit_reset_per_hour} per hour |",
            f"| Failed logins per account | {s.login_fail_threshold} in {s.throttle_window_minutes} min, then delays of {s.throttle_base_seconds}s doubling to at most {s.throttle_max_seconds}s (`429` `TOO_MANY_ATTEMPTS`) |",
            f"| Failed logins per IP | {s.login_ip_fail_threshold} in {s.throttle_window_minutes} min, same delay schedule |",
            f"| Password-reset links per account | {s.max_reset_tokens_per_hour} per hour (extra requests are silently ignored) |", "",
            "Defaults shown; all are settings (see `.env.example`).", "", "## Error codes", "", "| HTTP | Code |", "|---|---|"]
    out += [f"| {st} | `{c}` |" for st, c in _error_codes()]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    DOC.write_text(render(), encoding="utf-8")
    print(f"Wrote {DOC}")
