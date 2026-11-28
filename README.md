# SecureVault Pro

**Identity and access management with a security-first design.** SecureVault Pro handles sign-up and sign-in, server-side sessions,
role-based access, account administration and an auditable security trail, with a React front end and a FastAPI back end.

It is an **MCA academic project and portfolio piece**, built stage by stage and tested hard, but it has had no external security review and
**is not a certified or supported product**. Read [`docs/known-limitations.md`](docs/known-limitations.md) before relying on it. In particular,
**password recovery cannot work in production until an email provider is integrated.**

## What it does

| For users | For administrators |
|---|---|
| Register, sign in, sign out | Overview dashboard with live KPIs and charts |
| Forgot / reset password (single-use, 15-minute links) | Searchable, sortable, filterable user table |
| Profile (name, phone) and password change | Change roles, suspend and reactivate, revoke sessions (always confirmed) |
| See and end their own sessions on other devices | Security monitoring: failed and repeated logins, unauthorised attempts |
| Security center: recent sign-ins, failed attempts, recommendations | Searchable audit log with CSV export (itself audited) |
| Dark and light themes, responsive layout | Last-administrator and self-suspension protections |

Security properties: Argon2id passwords · opaque server-side sessions (HttpOnly cookie, rotation, revocation, idle and absolute expiry) ·
CSRF tokens plus origin checks · permission-based RBAC enforced on the server · progressive login throttling and per-IP rate limits ·
strict input validation and parameterised queries · security headers and CSP · append-only audit log · production start-up checks.
Details and honest gaps: [`docs/security-documentation.md`](docs/security-documentation.md).

## Quick start

Needs **Python 3.11+** and **Node 18+**. Two terminals.

**Backend**
```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1   (cmd: .venv\Scripts\activate.bat)
pip install -r requirements.txt
cp .env.example .env               # Windows PowerShell: Copy-Item .env.example .env
alembic upgrade head
python -m app.scripts.create_admin --email you@example.com --name "Your Name"   # prompts for a password
uvicorn main:app --reload
```
API docs at http://127.0.0.1:8000/docs (development only). Password-reset links are **printed in this terminal**: development simulation, nothing is emailed.

**Frontend**
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. The dev server proxies `/api` to the backend, so the session cookie stays first-party.
Administrators are taken to `/admin` after signing in; everyone else to `/dashboard`.

> The commands above were run on Linux (Python 3.12, Node 22). The Windows variants are **not verified**.

## Tests

```bash
cd backend  && pytest                       # SQLite, in memory
cd backend  && TEST_DATABASE_URL=postgresql+psycopg://user:pw@host/db pytest      # PostgreSQL (also runs the concurrency tests)
cd frontend && npm test                     # Vitest + React Testing Library + axe-core
cd frontend && npm run build                # type-check and production build
```

Test quality: `python -m tools.mutation_check` (backend, 44 deliberate breakages) and `python3 tools/mutation_check.py` (frontend, 11) confirm the tests
fail when security properties are removed. Coverage is about 99% (backend) and 97% (frontend) of lines, but see the mutation checks for what the numbers mean.
[`docs/test-matrix.md`](docs/test-matrix.md) maps each requirement to its tests.

## Documentation

| Document | Contents |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | Components, request pipeline, layering, design decisions |
| [`docs/database-design.md`](docs/database-design.md) | Tables, relationships, constraints, deletion rules, migrations *(generated)* |
| [`docs/authentication-flow.md`](docs/authentication-flow.md) | Registration, login, sessions, CSRF, recovery, revocation, with diagrams |
| [`docs/security-documentation.md`](docs/security-documentation.md) | Threat model, controls, OWASP mapping, operating securely |
| [`docs/api-documentation.md`](docs/api-documentation.md) | Every endpoint, its permission and fields *(generated)*; machine-readable `docs/openapi.json` |
| [`docs/event-catalogue.md`](docs/event-catalogue.md) | Audit events and what they may contain *(generated)* |
| [`docs/deployment.md`](docs/deployment.md) | Configuration reference, production deployment, what was and was not verified |
| [`docs/test-matrix.md`](docs/test-matrix.md) | Requirement → test traceability and mutation results |
| [`docs/known-limitations.md`](docs/known-limitations.md) | What is unverified, deliberate trade-offs, test gaps |
| [`docs/acceptance-review.md`](docs/acceptance-review.md) | The brief's acceptance criteria, one by one, with evidence |

Generated documents are rebuilt by `python -m app.scripts.generate_api_docs`, `generate_db_docs`, `generate_event_docs` and `export_openapi`;
tests fail when they are stale.

## Technology

| Layer | Stack |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS 3, React Router 7, Recharts, Lucide |
| Backend | Python 3.11+, FastAPI, Starlette, Pydantic 2, SQLAlchemy 2, Alembic, argon2-cffi, Uvicorn |
| Database | SQLite (development), PostgreSQL (production; the full test suite passes on it) |
| Tests | pytest, httpx, pytest-cov, Vitest, React Testing Library, axe-core |
| Deployment | nginx (verified), Docker Compose (written, **not run**) |

Exact versions are pinned in `backend/requirements.txt` and `frontend/package-lock.json`.

## Project layout

```
backend/    FastAPI app (api, schemas, services, repositories, models, security, middleware, core, database, scripts), migrations, tests, tools
frontend/   React app (pages, components, layouts, routes, context, hooks, services, utils, types) and tests
deploy/     nginx.conf, security-headers.conf, Docker env example, dev certificate script
docs/       documentation (see above)
docker-compose.yml
```

## Production in one paragraph

Set `APP_ENV=production`, a 32+ character `SECRET_KEY`, https origins and explicit hosts (the API **refuses to start** otherwise), use PostgreSQL behind nginx with TLS,
run the API as a restricted database role, schedule `python -m app.scripts.cleanup`, and integrate an email provider. Full steps and the verification status
of each piece: [`docs/deployment.md`](docs/deployment.md).

## Optional features from the brief

| Feature | Status |
|---|---|
| Admin audit report export | Done (CSV, audited) |
| PostgreSQL deployment configuration | Done and tested |
| Docker deployment | Written, **not run** |
| Email verification, TOTP multi-factor, QR setup, recovery codes, login notifications, password history, device/browser details, security timeline | Not built |
