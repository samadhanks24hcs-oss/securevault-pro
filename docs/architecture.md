# Architecture

SecureVault Pro is a two-tier web application: a React single-page app and a FastAPI JSON API, backed by one relational
database (SQLite in development, PostgreSQL in production). Everything security-relevant is decided **on the server**;
the browser holds one opaque cookie and renders what the API allows.

```mermaid
flowchart LR
    B["Browser<br/>React SPA"] -- "HTTPS" --> N["nginx<br/>TLS, static files,<br/>SPA security headers"]
    N -- "/api/* (localhost)" --> A
    subgraph A["FastAPI process"]
      direction TB
      M["Middleware stack"] --> R["Routers (HTTP only)"] --> S["Services (business rules,<br/>transactions, audit)"] --> P["Repositories (queries)"]
    end
    P --> D[("PostgreSQL / SQLite")]
    S -. "audit rows, same transaction" .-> D
```

## Request pipeline

Every `/api` request passes the same layers, outermost first. Order matters and is fixed in `backend/main.py`:

| # | Layer | What it does |
|---|---|---|
| 1 | `SecurityHeadersMiddleware` | Adds security headers and `X-Request-ID` to **every** response, including errors; `Cache-Control: no-store` on `/api`; HSTS in production. |
| 2 | `TrustedHostMiddleware` | Rejects unknown `Host` headers (explicit allowlist). |
| 3 | `CORSMiddleware` | Strict origin allowlist, credentials on, no wildcards. Sits outside the layers below so their errors still carry CORS headers. |
| 4 | `RateLimitMiddleware` | Per-IP sliding windows (global, register, forgot/reset password). |
| 5 | `RequestLimitsMiddleware` | Body ≤ 64 KB, JSON content type only, no chunked uploads: decided from headers before any body is read. |
| 6 | `CSRFMiddleware` | Every unsafe request carrying a session cookie needs a valid `X-CSRF-Token`; an `Origin` header, if present, must be allowlisted. Deny-by-default, so new routes are covered automatically. |
| 7 | Route dependencies | `get_current_session` (valid, unexpired, unrevoked session; account active) then `require_permission(...)`. |
| 8 | Handler | Pydantic validates the body (`extra="forbid"`), the service does the work. |

Unhandled exceptions are caught by a handler that returns a generic message plus a `reference` id; the detail goes only to the server log.

## Backend layers

```
backend/
  main.py                 app factory: middleware order, CORS, docs on/off
  app/
    api/        deps.py (session + permission dependencies), router.py, v1/{auth,users,admin}.py   HTTP only
    schemas/    Pydantic request/response models (strict: unknown fields rejected)
    services/   auth, session, user, admin, audit, throttle, export, email_simulator   business rules + transactions
    repositories/  users, sessions, reset_tokens, login_attempts, audit, stats          all database queries
    models/     SQLAlchemy models (users, sessions, password_reset_tokens, login_attempts, audit_logs)
    security/   passwords (Argon2id, policy), tokens, csrf, permissions (role → permission map)
    middleware/ security_headers, rate_limit, limits, csrf
    core/       config (settings + production checks), errors (one error format), events (audit catalogue)
    database/   base (UTC type), session, audit_guard (append-only triggers)
    scripts/    create_admin, cleanup, and the document generators
  migrations/   Alembic (0001 schema, 0002 phone + password date, 0003 audit append-only)
  tests/        pytest (SQLite by default; PostgreSQL with TEST_DATABASE_URL)
  tools/        mutation_check.py
```

Rules the code follows:

- **Routes do HTTP, services do rules.** Services own transactions: a state change and its audit row commit or roll back together.
  Two thin cases skip the service layer: simple read endpoints call a repository directly, and `PATCH /users/me` sets two fields itself.
- **One door to the database.** Queries live in `repositories/`; nothing builds SQL from strings.
- **One writer of audit rows** (`audit_service.record`), which validates metadata against the event catalogue. A test enforces this.
- **Authorization asks for permissions, not roles.** `ROLE_PERMISSIONS` maps roles to permissions; routes declare the permission they need.
  Adding a role (say `AUDITOR`) means editing that map. The role is read from the database on every request, so a demotion applies immediately.
- **Fail closed.** Unknown role → no permissions. Production start-up refuses unsafe configuration.

## Frontend

```
frontend/src/
  main.tsx, App.tsx       providers (theme, router, toasts, auth) and routes; admin screens are lazy-loaded
  routes/guards.tsx       ProtectedRoute / PublicOnlyRoute (UX only: the API enforces access)
  context/                AuthContext (session state), ThemeContext
  services/api.ts         the only place that calls the API; CSRF token held in memory
  layouts/                Public, Auth, Dashboard (user and admin variants)
  pages/                  Landing, auth pages, dashboard/*, admin/*
  components/             forms, ui (cards, badges, skeletons, alerts), dialogs, toasts, admin parts
  hooks/ utils/ types/    useAsync/useQuery, validation (mirrors server rules), formatting, API types
```

- **Auth state.** On load the app calls `GET /auth/session`; the answer sets the user and the CSRF token (kept only in module memory,
  never in web storage). Any API call that finds the session gone flips the app to signed-out or "session expired".
- **The browser is never trusted.** Client validation exists for convenience and mirrors the server rules; route guards only choose which screen to show.
- **Rendering.** React escapes all text; the codebase has no `innerHTML`/`dangerouslySetInnerHTML` (a test scans for it). Hostile data is shown as text.
- **Performance.** The charting library is only downloaded when an administrator opens the overview.
- **Contract.** `docs/openapi.json` is generated from the backend; a frontend test checks every API call against it.

## Environments

| | Development | Production |
|---|---|---|
| Database | SQLite file | PostgreSQL |
| Frontend | Vite dev server proxies `/api` to the API (same origin) | nginx serves the built files and proxies `/api` |
| Cookie `Secure` | off | on |
| HSTS | off | on |
| API docs (`/docs`) | on | off |
| Password-reset links | printed to the server console, labelled as a simulation | **not delivered**: no email provider exists (see known limitations) |
| Start-up checks | permissive | refuses to start without a strong secret, https origins, explicit hosts, rate limiting on |

## Why these choices

| Decision | Reason | Cost |
|---|---|---|
| Server-side sessions, not JWTs | Instant revocation (logout, suspension, password change), nothing readable in the browser | A database lookup per request |
| CSRF token = HMAC of the session cookie | Bound to one session, stateless, rotates with the session | Depends on `SECRET_KEY` secrecy |
| Same-origin deployment behind nginx | First-party cookie, no CORS in production | One host name |
| Permissions instead of role checks | New roles without touching routes | A little indirection |
| Triggers on `audit_logs` | Protects the log from bugs and from the application's own code | Owner/superuser can still drop them (documented) |
| In-memory rate limiter | No extra infrastructure | Per process; needs a shared store to scale out |
| Generated docs (API, database, events) | Cannot drift from the code; tests fail if stale | One command to regenerate |

## Extending the system

- **New role:** add it to `ROLE_PERMISSIONS` and the `role` CHECK constraint (new migration); no route changes.
- **New endpoint:** declare `Depends(require_permission(...))`; CSRF, size limits, rate limiting and headers apply automatically; run
  `python -m app.scripts.export_openapi` and `generate_api_docs`.
- **New audit event:** add it to `EventType` and `CATALOGUE` (with its allowed metadata keys), run `generate_event_docs`.
- **New table:** model + migration, then `generate_db_docs`. Do not alter `audit_logs` without re-installing its triggers.
