# Database design

_Generated from the SQLAlchemy models and migrations by `python -m app.scripts.generate_db_docs`. Do not edit by hand._

SQLite is used for development and tests; PostgreSQL is supported and the full test suite also passes against it (`TEST_DATABASE_URL=postgresql+psycopg://... pytest`). All access goes through SQLAlchemy's ORM/Core with bound parameters; there is no string-built SQL in request handling. Timestamps are timezone-aware UTC everywhere (a custom column type rejects naive datetimes).

## Entity relationships

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : "owns (CASCADE)"
    USERS ||--o{ PASSWORD_RESET_TOKENS : "owns (CASCADE)"
    USERS ||--o{ AUDIT_LOGS : "recorded for (SET NULL)"
    LOGIN_ATTEMPTS }o..o| USERS : "matched by email text, no FK"
```

## `users`

`email` is stored lowercase and is unique (case-insensitive by construction: the API lowercases before every lookup and insert). `role` and `account_status` are guarded by CHECK constraints, so a bug cannot store an unknown role. `password_hash` is an Argon2id string; no plaintext is ever stored. `password_changed_at` drives the "password age" recommendation.

| Column | Type | Nullable | Keys | Default |
|---|---|---|---|---|
| `id` | INTEGER | no | PK |  |
| `full_name` | VARCHAR(100) | no |  |  |
| `email` | VARCHAR(254) | no | UNIQUE |  |
| `password_hash` | VARCHAR(255) | no |  |  |
| `role` | VARCHAR(20) | no |  | app-side default |
| `account_status` | VARCHAR(20) | no |  | app-side default |
| `created_at` | DATETIME | no |  | app-side default |
| `updated_at` | DATETIME | no |  | app-side default |
| `last_login` | DATETIME | yes |  |  |
| `phone` | VARCHAR(20) | yes |  |  |
| `password_changed_at` | DATETIME | yes |  |  |

**Indexes:** `ix_users_email` (email) unique; `ix_users_role_status` (role, account_status)

**Check constraints:** `ck_users_role_valid`: `role IN ('ADMIN','USER')`; `ck_users_status_valid`: `account_status IN ('ACTIVE','SUSPENDED')`

## `sessions`

Only the SHA-256 of the session token is stored; the raw token exists only in the browser's HttpOnly cookie. A row is *active* when `revoked_at` is NULL and `expires_at` is in the future (and the 12-hour absolute cap has not passed, measured from `created_at`). Rotation keeps `created_at` so it cannot extend the absolute lifetime. Rows are deleted with their user (CASCADE).

| Column | Type | Nullable | Keys | Default |
|---|---|---|---|---|
| `id` | INTEGER | no | PK |  |
| `user_id` | INTEGER | no | FK → `users.id` (ON DELETE CASCADE) |  |
| `session_token_hash` | VARCHAR(64) | no | UNIQUE |  |
| `created_at` | DATETIME | no |  | app-side default |
| `last_activity` | DATETIME | no |  | app-side default |
| `expires_at` | DATETIME | no |  |  |
| `revoked_at` | DATETIME | yes |  |  |

**Indexes:** `ix_sessions_user_expires` (user_id, expires_at)

## `password_reset_tokens`

Only the SHA-256 of the token is stored. A token is usable once: `used_at` is flipped with an atomic `UPDATE ... WHERE used_at IS NULL`, so concurrent attempts cannot both win. Deleted with the user (CASCADE).

| Column | Type | Nullable | Keys | Default |
|---|---|---|---|---|
| `id` | INTEGER | no | PK |  |
| `user_id` | INTEGER | no | FK → `users.id` (ON DELETE CASCADE) |  |
| `token_hash` | VARCHAR(64) | no | UNIQUE |  |
| `created_at` | DATETIME | no |  | app-side default |
| `expires_at` | DATETIME | no |  |  |
| `used_at` | DATETIME | yes |  |  |

**Indexes:** `ix_reset_user_created` (user_id, created_at)

## `login_attempts`

Deliberately **no foreign key**: attempts against unknown emails must be recorded for throttling and monitoring. `email_identifier` holds an email-looking value or the literal `[invalid-identifier]` (a password pasted into the email box is never persisted). Short-lived: purged by `python -m app.scripts.cleanup` after the retention window.

| Column | Type | Nullable | Keys | Default |
|---|---|---|---|---|
| `id` | INTEGER | no | PK |  |
| `email_identifier` | VARCHAR(254) | no |  |  |
| `ip_address` | VARCHAR(45) | no |  |  |
| `success` | BOOLEAN | no |  |  |
| `created_at` | DATETIME | no |  | app-side default |

**Indexes:** `ix_attempts_email_created` (email_identifier, created_at); `ix_attempts_ip_created` (ip_address, created_at)

## `audit_logs`

**Append-only.** Database triggers reject every UPDATE and DELETE (and TRUNCATE on PostgreSQL) except the foreign key's own `ON DELETE SET NULL`, so deleting a user keeps their history. `metadata` is a JSON object limited to the keys declared for each event in the catalogue (see `event-catalogue.md`); secrets are never stored. Never purged by the cleanup job.

| Column | Type | Nullable | Keys | Default |
|---|---|---|---|---|
| `id` | INTEGER | no | PK |  |
| `user_id` | INTEGER | yes | FK → `users.id` (ON DELETE SET NULL) |  |
| `event_type` | VARCHAR(50) | no |  |  |
| `ip_address` | VARCHAR(45) | yes |  |  |
| `metadata` | JSON | yes |  |  |
| `created_at` | DATETIME | no |  | app-side default |

**Indexes:** `ix_audit_type_created` (event_type, created_at); `ix_audit_user_created` (user_id, created_at)

## Deletion behaviour

| Parent → child | When the parent is deleted |
|---|---|
| `users` → `sessions` | child rows deleted (CASCADE) |
| `users` → `password_reset_tokens` | child rows deleted (CASCADE) |
| `users` → `audit_logs` | `user_id` set to NULL; the event itself is kept (SET NULL, the only change the append-only guard permits) |
| `users` → `login_attempts` | no relationship; rows age out via the retention job |

There is no account-deletion feature in the application. These rules apply to deletions performed directly in the database.

## Migrations

Managed with Alembic (`alembic upgrade head`). On PostgreSQL, a test runs the full upgrade to head on an empty database and downgrades the last revision.

| Revision | Purpose |
|---|---|
| `0001` | initial schema |
| `0002` | add phone and password_changed_at |
| `0003` | audit_logs becomes append-only (database triggers) |

A migration that rebuilds `audit_logs` on SQLite drops its triggers; re-run the statements in `app/database/audit_guard.py` afterwards.

## Design decisions

- **Normalisation:** the schema is in third normal form: users, their sessions and reset tokens are separate tables keyed by `user_id`; no column repeats data that belongs to another table. Audit rows copy no user attributes (the email shown in the admin view is joined at read time).
- **Secrets at rest:** only hashes of high-entropy tokens (SHA-256) and Argon2id password hashes are stored. SHA-256 without salt is appropriate for 256-bit random tokens; it would not be for passwords.
- **Integrity in the database, not just the app:** unique email, CHECK constraints on role/status, foreign keys with explicit deletion behaviour (SQLite foreign keys are switched on explicitly), and the audit-log guard.
- **Indexes follow the queries:** session lookup by token hash (unique), a user's active sessions, throttling by email and by IP within a time window, audit views by event type and by user over time.
