# Deployment

Read the **verification status** first: parts of this guide were tested end to end on a real stack, others were written but could not be run.

## Verification status

| Piece | Status |
|---|---|
| API in production mode on **PostgreSQL** (migrations, create-admin, uvicorn flags) | **Verified** (PostgreSQL 16-class server, Linux, Python 3.12) |
| Start-up refusal with unsafe production settings | **Verified** |
| nginx 1.24: `deploy/nginx.conf` + `security-headers.conf` with TLS, SPA fallback, asset caching, http→https redirect, header output, proxying, forwarded-IP handling, 413 at 64 KB | **Verified** on a live local stack (a header-inheritance bug was found and fixed this way) |
| Production-built frontend running under the CSP **in a real browser** | **Not verified** (no browser available) |
| `Dockerfile`s and `docker-compose.yml` | **Not run** (no Docker available). Syntax-checked, and every step they perform was run directly. Expect to fix small things on first use. |
| systemd unit below | **Not run** |
| Windows (development or production) | **Not verified** |
| Email delivery for password reset | **Not implemented** |

## Configuration reference

All settings are environment variables (or a `backend/.env` file). Defaults suit development.

| Variable | Default | Meaning |
|---|---|---|
| `APP_ENV` | `development` | `production` switches on Secure cookies, HSTS, hides API docs and enforces the start-up checks |
| `DATABASE_URL` | `sqlite:///./securevault.db` | SQLAlchemy URL; production: `postgresql+psycopg://user:pass@host/db` (URL-encode special characters in the password) |
| `SECRET_KEY` | `change-me` | Signs CSRF tokens. **Production: ≥ 32 random characters** or the API refuses to start |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated exact origins. Production: `https://` only |
| `FRONTEND_URL` | `http://localhost:5173` | Used to build reset links. Production: `https://` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Accepted `Host` headers. Production: explicit hostnames, no wildcards |
| `EXPOSE_DOCS` | unset | `true`/`false` to force `/docs` on/off (default: on in development, off in production) |
| `SESSION_TTL_MINUTES` | `60` | Idle timeout (sliding) |
| `SESSION_ABSOLUTE_MAX_HOURS` | `12` | Hard session lifetime |
| `RESET_TOKEN_TTL_MINUTES` | `15` | Reset-link lifetime |
| `MAX_RESET_TOKENS_PER_HOUR` | `3` | Reset links per account per hour |
| `LOGIN_FAIL_THRESHOLD` | `5` | Failures per account before delays start |
| `LOGIN_IP_FAIL_THRESHOLD` | `20` | Failures per IP before delays start |
| `THROTTLE_WINDOW_MINUTES` | `15` | Window for counting failures |
| `THROTTLE_BASE_SECONDS` | `60` | First delay (doubles per extra failure) |
| `THROTTLE_MAX_SECONDS` | `900` | Longest delay |
| `MAX_BODY_BYTES` | `65536` | Request size limit |
| `RATE_LIMIT_ENABLED` | `true` | Must stay on in production |
| `RATE_LIMIT_GLOBAL_PER_MINUTE` | `600` | Per-IP requests to `/api` per minute |
| `RATE_LIMIT_REGISTER_PER_HOUR` | `10` | Per-IP registrations per hour |
| `RATE_LIMIT_FORGOT_PER_HOUR` | `10` | Per-IP reset requests per hour |
| `RATE_LIMIT_RESET_PER_HOUR` | `20` | Per-IP reset completions per hour |
| `RETENTION_SESSIONS_DAYS` | `7` | Days to keep expired/revoked sessions |
| `RETENTION_RESET_TOKENS_DAYS` | `1` | Days to keep spent/expired reset tokens |
| `RETENTION_LOGIN_ATTEMPTS_DAYS` | `35` | Days to keep login attempts (keep ≥ 30: the admin chart reads 30 days) |

## Option A: Linux host with nginx (the verified path)

Prerequisites: Python 3.11+, Node 18+, PostgreSQL, nginx, a domain and TLS certificate (e.g. certbot).

```bash
# 1. Database
sudo -u postgres psql -c "CREATE USER securevault WITH PASSWORD '<password>';"
sudo -u postgres psql -c "CREATE DATABASE securevault OWNER securevault;"

# 2. API
cd /opt/securevault/backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-postgres.txt
cat > /etc/securevault/api.env <<'ENV'
APP_ENV=production
SECRET_KEY=<48+ random characters>
DATABASE_URL=postgresql+psycopg://securevault:<password>@localhost/securevault
CORS_ORIGINS=https://app.example.com
FRONTEND_URL=https://app.example.com
ALLOWED_HOSTS=app.example.com
ENV
set -a; . /etc/securevault/api.env; set +a
alembic upgrade head
python -m app.scripts.create_admin --email you@example.com --name "Your Name"

# 3. Frontend
cd ../frontend && npm ci && npm run build        # output: frontend/dist
sudo mkdir -p /var/www/securevault && sudo cp -r dist /var/www/securevault/

# 4. nginx (edit the host name and certificate paths first)
sudo cp ../deploy/security-headers.conf /etc/nginx/snippets/securevault-security-headers.conf
sudo cp ../deploy/nginx.conf /etc/nginx/conf.d/securevault.conf
sudo nginx -t && sudo systemctl reload nginx
```

Run the API as a service (**example, not run**), bound to localhost only:

```ini
# /etc/systemd/system/securevault-api.service
[Unit]
Description=SecureVault Pro API
After=network.target postgresql.service

[Service]
User=securevault
WorkingDirectory=/opt/securevault/backend
EnvironmentFile=/etc/securevault/api.env
ExecStart=/opt/securevault/backend/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1 --no-server-header
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

Daily retention job: `python -m app.scripts.cleanup` (cron or a systemd timer, with the same environment).
Keep `/etc/securevault/api.env` readable only by the service user (`chmod 600`).

**Least-privilege database role (recommended).** Run migrations as the owner, but run the API as a role that cannot alter the audit log:
```sql
REVOKE UPDATE, DELETE, TRUNCATE, TRIGGER ON audit_logs FROM securevault_app;
GRANT SELECT, INSERT ON audit_logs TO securevault_app;
```

**Smoke test after deploying** (all were run against the verified stack):
```bash
curl -sI https://app.example.com/ | grep -i -E "strict-transport|content-security|x-frame"   # SPA headers present
curl -s  https://app.example.com/api/v1/auth/session                                        # 401 JSON, not HTML
curl -sI https://app.example.com/docs                                                       # 200 but it is the SPA page, never API docs
curl -s -o /dev/null -w "%{http_code}\n" http://app.example.com/                           # 301 to https
```

## Option B: Docker Compose (not run)

```bash
cp deploy/.env.docker.example .env      # edit: POSTGRES_PASSWORD (letters/digits), SECRET_KEY (48+ chars), PUBLIC_ORIGIN, PUBLIC_HOST
sh deploy/make-dev-cert.sh              # self-signed, local trials only; mount real certificates in production
docker compose up --build               # https://localhost
docker compose exec api python -m app.scripts.create_admin --email you@example.com --name "Your Name"
```

The API container runs migrations on start and is not published to the host; only the nginx container is. Its uvicorn trusts forwarded headers from any
client (`--forwarded-allow-ips '*'`) **only because** nothing but the web container can reach it; do not publish port 8000 without restricting that.

## Option C: development on Windows (not verified)

Written for PowerShell; the equivalent commands ran on Linux. See the README for the full quick start.

```powershell
cd backend
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1        # if blocked: Set-ExecutionPolicy -Scope Process RemoteSigned
pip install -r requirements.txt
Copy-Item .env.example .env
alembic upgrade head
python -m app.scripts.create_admin --email you@example.com --name "Your Name"
uvicorn main:app --reload
# second terminal
cd frontend; npm install; npm run dev
```

Production on Windows is not documented; use WSL2 or Docker.

## Upgrading

```bash
git pull   # or unpack the new release
pip install -r requirements.txt -r requirements-postgres.txt && npm ci && npm run build
alembic upgrade head       # back up the database first
sudo systemctl restart securevault-api && sudo cp -r dist/* /var/www/securevault/dist/
```

## Backups and recovery

Not automated. Back up PostgreSQL with `pg_dump` and test restoring. Restoring an old backup also restores old password hashes and revoked-session
state; after any restore consider revoking all sessions (`UPDATE sessions SET revoked_at = now() WHERE revoked_at IS NULL;`).
