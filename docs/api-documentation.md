# API documentation

_Generated from the application's routes and OpenAPI schema by `python -m app.scripts.generate_api_docs`. Do not edit by hand. The machine-readable schema is `docs/openapi.json`; a running server also serves interactive Swagger UI at `/docs` in development (disabled in production)._

## Conventions

- **Base path:** `/api/v1`. All bodies are JSON (`Content-Type: application/json`); other types get `415`. Bodies are limited to 64 KB (`413`); chunked uploads get `411`.
- **Authentication:** an opaque, `HttpOnly` session cookie (`sv_session`, path `/api`) set by login. There are no bearer tokens.
- **CSRF:** every `POST`/`PATCH`/`DELETE` made with a session cookie must send `X-CSRF-Token` (returned by login and `GET /auth/session`, rotated when the session is rotated). Pre-login endpoints that need no session are exempt: `/auth/forgot-password`, `/auth/login`, `/auth/register`, `/auth/reset-password`. If an `Origin` header is sent it must be on the CORS allowlist.
- **Authorization:** the *Access* column shows the permission each endpoint requires. Permissions are read from the code; roles map to permissions in `app/security/permissions.py`. Every `/admin` route additionally requires `admin:dashboard`.
- **Errors:** always `{"error": {"code": "...", "message": "...", "details": [{"field", "message"}]?, "reference"?}}`. Validation errors never echo submitted values. `reference` (500s only) matches the `X-Request-ID` response header and the server log.
- **Every response** carries `X-Request-ID` and the security headers; `/api` responses are `Cache-Control: no-store`.

## Endpoint index

| Method | Path | Access | CSRF token | Success |
|---|---|---|---|---|
| POST | `/auth/register` | public | not required (pre-login) | 201 |
| POST | `/auth/login` | public | not required (pre-login) | 200 |
| POST | `/auth/logout` | public | required | 204 |
| POST | `/auth/forgot-password` | public | not required (pre-login) | 202 |
| POST | `/auth/reset-password` | public | not required (pre-login) | 200 |
| GET | `/auth/session` | session | no | 200 |
| GET | `/users/me` | session + `profile:read` | no | 200 |
| PATCH | `/users/me` | session + `profile:update` | required | 200 |
| GET | `/users/me/activity` | session + `activity:read_own` | no | 200 |
| POST | `/users/change-password` | session + `password:change` | required | 200 |
| GET | `/users/me/sessions` | session + `sessions:manage_own` | no | 200 |
| DELETE | `/users/me/sessions/{session_id}` | session + `sessions:manage_own` | required | 204 |
| DELETE | `/users/me/sessions` | session + `sessions:manage_own` | required | 200 |
| GET | `/admin/overview` | session + `admin:dashboard` | no | 200 |
| GET | `/admin/activity` | session + `admin:dashboard` | no | 200 |
| GET | `/admin/users` | session + `admin:dashboard`, `users:read` | no | 200 |
| GET | `/admin/users/{user_id}` | session + `admin:dashboard`, `users:read` | no | 200 |
| PATCH | `/admin/users/{user_id}/role` | session + `admin:dashboard`, `users:update_role` | required | 200 |
| PATCH | `/admin/users/{user_id}/status` | session + `admin:dashboard`, `users:update_status` | required | 200 |
| DELETE | `/admin/users/{user_id}/sessions` | session + `admin:dashboard`, `users:revoke_sessions` | required | 200 |
| GET | `/admin/audit-logs` | session + `admin:dashboard`, `audit:read` | no | 200 |
| GET | `/admin/audit-logs/export` | session + `admin:dashboard`, `audit:export` | no | 200 |
| GET | `/admin/event-types` | session + `admin:dashboard`, `audit:read` | no | 200 |
| GET | `/admin/security-events` | session + `admin:dashboard`, `audit:read` | no | 200 |

## Endpoints

### `POST /auth/register`

Register.

**Access:** public.  **CSRF token:** not required (pre-login).

| Body field | Type | Required |
|---|---|---|
| `full_name` | string (min 2, max 100) | yes |
| `email` | string (email) | yes |
| `password` | string (max 256) | yes |
| `confirm_password` | string (max 256) | yes |

**201 response:** `UserOut`

| Field | Type | Always present |
|---|---|---|
| `id` | integer | yes |
| `full_name` | string | yes |
| `email` | string | yes |
| `role` | string | yes |
| `account_status` | string | yes |
| `created_at` | string (date-time) | yes |
| `last_login` | string (date-time) (nullable) | yes |
| `phone` | string (nullable) | yes |
| `password_changed_at` | string (date-time) (nullable) | yes |

### `POST /auth/login`

Login.

**Access:** public.  **CSRF token:** not required (pre-login).

| Body field | Type | Required |
|---|---|---|
| `email` | string (min 3, max 254) | yes |
| `password` | string (min 1, max 256) | yes |

**200 response:** `AuthOut`

| Field | Type | Always present |
|---|---|---|
| `user` | UserOut | yes |
| `csrf_token` | string | yes |

### `POST /auth/logout`

Logout.

**Access:** public.  **CSRF token:** required.

**204 response:** no body.

### `POST /auth/forgot-password`

Forgot password.

**Access:** public.  **CSRF token:** not required (pre-login).

| Body field | Type | Required |
|---|---|---|
| `email` | string (min 3, max 254) | yes |

**202 response:** `MessageOut`

| Field | Type | Always present |
|---|---|---|
| `message` | string | yes |

### `POST /auth/reset-password`

Reset password.

**Access:** public.  **CSRF token:** not required (pre-login).

| Body field | Type | Required |
|---|---|---|
| `token` | string (min 20, max 200) | yes |
| `new_password` | string (max 256) | yes |
| `confirm_password` | string (max 256) | yes |

**200 response:** `MessageOut`

| Field | Type | Always present |
|---|---|---|
| `message` | string | yes |

### `GET /auth/session`

Session info.

**Access:** session.  **CSRF token:** no.

**200 response:** `SessionInfo`

| Field | Type | Always present |
|---|---|---|
| `user` | UserOut | yes |
| `session` | SessionOut | yes |
| `csrf_token` | string | yes |

### `GET /users/me`

Me.

**Access:** session + `profile:read`.  **CSRF token:** no.

**200 response:** `UserOut`

| Field | Type | Always present |
|---|---|---|
| `id` | integer | yes |
| `full_name` | string | yes |
| `email` | string | yes |
| `role` | string | yes |
| `account_status` | string | yes |
| `created_at` | string (date-time) | yes |
| `last_login` | string (date-time) (nullable) | yes |
| `phone` | string (nullable) | yes |
| `password_changed_at` | string (date-time) (nullable) | yes |

### `PATCH /users/me`

Update me.

**Access:** session + `profile:update`.  **CSRF token:** required.

| Body field | Type | Required |
|---|---|---|
| `full_name` | string (max 100) (nullable) | no |
| `phone` | string (max 20) (nullable) | no |

**200 response:** `UserOut`

| Field | Type | Always present |
|---|---|---|
| `id` | integer | yes |
| `full_name` | string | yes |
| `email` | string | yes |
| `role` | string | yes |
| `account_status` | string | yes |
| `created_at` | string (date-time) | yes |
| `last_login` | string (date-time) (nullable) | yes |
| `phone` | string (nullable) | yes |
| `password_changed_at` | string (date-time) (nullable) | yes |

### `GET /users/me/activity`

My activity.

**Access:** session + `activity:read_own`.  **CSRF token:** no.

**200 response:** `ActivityOut`

| Field | Type | Always present |
|---|---|---|
| `successful_logins` | array of ActivityItem | yes |
| `failed_logins` | array of ActivityItem | yes |

### `POST /users/change-password`

Change password.

**Access:** session + `password:change`.  **CSRF token:** required.

| Body field | Type | Required |
|---|---|---|
| `current_password` | string (min 1, max 256) | yes |
| `new_password` | string (min 1, max 256) | yes |
| `confirm_password` | string (min 1, max 256) | yes |

**200 response:** `ChangePasswordOut`

| Field | Type | Always present |
|---|---|---|
| `message` | string | yes |
| `csrf_token` | string | yes |

### `GET /users/me/sessions`

My sessions.

**Access:** session + `sessions:manage_own`.  **CSRF token:** no.

**200 response:** `array of SessionListItem`

| Field | Type | Always present |
|---|---|---|
| `id` | integer | yes |
| `created_at` | string (date-time) | yes |
| `last_activity` | string (date-time) | yes |
| `expires_at` | string (date-time) | yes |
| `is_current` | boolean | yes |

### `DELETE /users/me/sessions/{session_id}`

Revoke my session.

**Access:** session + `sessions:manage_own`.  **CSRF token:** required.

Path parameters: `session_id` (integer)

**204 response:** no body.

### `DELETE /users/me/sessions`

Revoke my other sessions.

**Access:** session + `sessions:manage_own`.  **CSRF token:** required.

**200 response:** `RevokedCount`

| Field | Type | Always present |
|---|---|---|
| `revoked` | integer | yes |

### `GET /admin/overview`

Overview.

**Access:** session + `admin:dashboard`.  **CSRF token:** no.

**200 response:** `Overview`

| Field | Type | Always present |
|---|---|---|
| `total_users` | integer | yes |
| `active_accounts` | integer | yes |
| `suspended_accounts` | integer | yes |
| `administrators` | integer | yes |
| `recent_registrations_7d` | integer | yes |
| `failed_logins_24h` | integer | yes |
| `active_sessions` | integer | yes |
| `security_events_24h` | integer | yes |

### `GET /admin/activity`

Activity.

**Access:** session + `admin:dashboard`.  **CSRF token:** no.

| Query parameter | Type | Required |
|---|---|---|
| `days` | integer (min 1, max 30) | no |

**200 response:** `ActivitySeries`

| Field | Type | Always present |
|---|---|---|
| `days` | array of DayPoint | yes |
| `events` | array of EventCount | yes |

### `GET /admin/users`

List users.

**Access:** session + `admin:dashboard`, `users:read`.  **CSRF token:** no.

| Query parameter | Type | Required |
|---|---|---|
| `q` | string (max 100) (nullable) | no |
| `role` | `ADMIN` / `USER` (nullable) | no |
| `status` | `ACTIVE` / `SUSPENDED` (nullable) | no |
| `sort_by` | `id` / `full_name` / `email` / `role` / `account_status` / `created_at` / `last_login` | no |
| `order` | `asc` / `desc` | no |
| `page` | integer (min 1, max 100000) | no |
| `page_size` | integer (min 1, max 100) | no |

**200 response:** `UserPage`

| Field | Type | Always present |
|---|---|---|
| `items` | array of AdminUserOut | yes |
| `total` | integer | yes |
| `page` | integer | yes |
| `page_size` | integer | yes |

### `GET /admin/users/{user_id}`

User detail.

**Access:** session + `admin:dashboard`, `users:read`.  **CSRF token:** no.

Path parameters: `user_id` (integer)

**200 response:** `AdminUserDetail`

| Field | Type | Always present |
|---|---|---|
| `id` | integer | yes |
| `full_name` | string | yes |
| `email` | string | yes |
| `role` | string | yes |
| `account_status` | string | yes |
| `created_at` | string (date-time) | yes |
| `updated_at` | string (date-time) | yes |
| `last_login` | string (date-time) (nullable) | yes |
| `active_sessions` | integer | yes |
| `failed_logins_24h` | integer | yes |

### `PATCH /admin/users/{user_id}/role`

Change role.

**Access:** session + `admin:dashboard`, `users:update_role`.  **CSRF token:** required.

Path parameters: `user_id` (integer)

| Body field | Type | Required |
|---|---|---|
| `role` | `ADMIN` / `USER` | yes |

**200 response:** `AdminUserOut`

| Field | Type | Always present |
|---|---|---|
| `id` | integer | yes |
| `full_name` | string | yes |
| `email` | string | yes |
| `role` | string | yes |
| `account_status` | string | yes |
| `created_at` | string (date-time) | yes |
| `updated_at` | string (date-time) | yes |
| `last_login` | string (date-time) (nullable) | yes |

### `PATCH /admin/users/{user_id}/status`

Change status.

**Access:** session + `admin:dashboard`, `users:update_status`.  **CSRF token:** required.

Path parameters: `user_id` (integer)

| Body field | Type | Required |
|---|---|---|
| `status` | `ACTIVE` / `SUSPENDED` | yes |
| `reason` | string (max 200) (nullable) | no |

**200 response:** `AdminUserOut`

| Field | Type | Always present |
|---|---|---|
| `id` | integer | yes |
| `full_name` | string | yes |
| `email` | string | yes |
| `role` | string | yes |
| `account_status` | string | yes |
| `created_at` | string (date-time) | yes |
| `updated_at` | string (date-time) | yes |
| `last_login` | string (date-time) (nullable) | yes |

### `DELETE /admin/users/{user_id}/sessions`

Revoke sessions.

**Access:** session + `admin:dashboard`, `users:revoke_sessions`.  **CSRF token:** required.

Path parameters: `user_id` (integer)

**200 response:** `RevokedCount`

| Field | Type | Always present |
|---|---|---|
| `revoked` | integer | yes |

### `GET /admin/audit-logs`

Audit logs.

**Access:** session + `admin:dashboard`, `audit:read`.  **CSRF token:** no.

| Query parameter | Type | Required |
|---|---|---|
| `event_type` | `USER_REGISTERED` / `LOGIN_SUCCESS` / `LOGIN_FAILED` / `LOGOUT` / `PASSWORD_CHANGED` / `PASSWORD_RESET_REQUESTED` / `PASSWORD_RESET_COMPLETED` / `SESSION_REVOKED` / `ACCOUNT_SUSPENDED` / `ACCOUNT_REACTIVATED` / `ROLE_CHANGED` / `UNAUTHORIZED_ACCESS_ATTEMPT` / `AUDIT_EXPORTED` (nullable) | no |
| `user_id` | integer (nullable) | no |
| `q` | string (max 100) (nullable) | no |
| `date_from` | string (date-time) (nullable) | no |
| `date_to` | string (date-time) (nullable) | no |
| `page` | integer (min 1, max 100000) | no |
| `page_size` | integer (min 1, max 100) | no |

**200 response:** `AuditPage`

| Field | Type | Always present |
|---|---|---|
| `items` | array of AuditLogOut | yes |
| `total` | integer | yes |
| `page` | integer | yes |
| `page_size` | integer | yes |

### `GET /admin/audit-logs/export`

Export audit logs.

CSV of the filtered audit log, capped at MAX_EXPORT_ROWS. The export itself is audited (after the CSV is     built, so it never contains its own record).

**Access:** session + `admin:dashboard`, `audit:export`.  **CSRF token:** no.

| Query parameter | Type | Required |
|---|---|---|
| `event_type` | `USER_REGISTERED` / `LOGIN_SUCCESS` / `LOGIN_FAILED` / `LOGOUT` / `PASSWORD_CHANGED` / `PASSWORD_RESET_REQUESTED` / `PASSWORD_RESET_COMPLETED` / `SESSION_REVOKED` / `ACCOUNT_SUSPENDED` / `ACCOUNT_REACTIVATED` / `ROLE_CHANGED` / `UNAUTHORIZED_ACCESS_ATTEMPT` / `AUDIT_EXPORTED` (nullable) | no |
| `user_id` | integer (nullable) | no |
| `q` | string (max 100) (nullable) | no |
| `date_from` | string (date-time) (nullable) | no |
| `date_to` | string (date-time) (nullable) | no |

**200 response:** `text/csv` (UTF-8 with BOM) attachment; headers `Content-Disposition`, `X-Export-Rows`, `X-Export-Truncated`.

### `GET /admin/event-types`

Event types.

**Access:** session + `admin:dashboard`, `audit:read`.  **CSRF token:** no.

**200 response:** `array of EventInfo`

| Field | Type | Always present |
|---|---|---|
| `event_type` | string | yes |
| `description` | string | yes |
| `severity` | string | yes |
| `security_relevant` | boolean | yes |
| `metadata_keys` | array of string | yes |
| `actor` | string | yes |

### `GET /admin/security-events`

Security events.

**Access:** session + `admin:dashboard`, `audit:read`.  **CSRF token:** no.

| Query parameter | Type | Required |
|---|---|---|
| `event_type` | `USER_REGISTERED` / `LOGIN_SUCCESS` / `LOGIN_FAILED` / `LOGOUT` / `PASSWORD_CHANGED` / `PASSWORD_RESET_REQUESTED` / `PASSWORD_RESET_COMPLETED` / `SESSION_REVOKED` / `ACCOUNT_SUSPENDED` / `ACCOUNT_REACTIVATED` / `ROLE_CHANGED` / `UNAUTHORIZED_ACCESS_ATTEMPT` / `AUDIT_EXPORTED` (nullable) | no |
| `q` | string (max 100) (nullable) | no |
| `date_from` | string (date-time) (nullable) | no |
| `date_to` | string (date-time) (nullable) | no |
| `page` | integer (min 1, max 100000) | no |
| `page_size` | integer (min 1, max 100) | no |

**200 response:** `SecurityEventsPage`

| Field | Type | Always present |
|---|---|---|
| `items` | array of AuditLogOut | yes |
| `total` | integer | yes |
| `page` | integer | yes |
| `page_size` | integer | yes |
| `repeated_failures` | array of RepeatedFailure | yes |

## Rate limits

Per client IP, in addition to the per-account login throttling. Exceeding a limit returns `429` `RATE_LIMITED` with `Retry-After`.

| Scope | Limit |
|---|---|
| All `/api` requests | 600 per minute |
| `POST /auth/register` | 10 per hour |
| `POST /auth/forgot-password` | 10 per hour |
| `POST /auth/reset-password` | 20 per hour |
| Failed logins per account | 5 in 15 min, then delays of 60s doubling to at most 900s (`429` `TOO_MANY_ATTEMPTS`) |
| Failed logins per IP | 20 in 15 min, same delay schedule |
| Password-reset links per account | 3 per hour (extra requests are silently ignored) |

Defaults shown; all are settings (see `.env.example`).

## Error codes

| HTTP | Code |
|---|---|
| 400 | `BAD_REQUEST` |
| 400 | `CANNOT_REVOKE_CURRENT` |
| 400 | `CANNOT_SUSPEND_SELF` |
| 400 | `INVALID_CURRENT_PASSWORD` |
| 400 | `INVALID_RESET_TOKEN` |
| 401 | `INVALID_CREDENTIALS` |
| 401 | `NOT_AUTHENTICATED` |
| 401 | `SESSION_EXPIRED` |
| 403 | `ACCOUNT_SUSPENDED` |
| 403 | `CSRF_FAILED` |
| 403 | `CSRF_ORIGIN` |
| 403 | `FORBIDDEN` |
| 404 | `NOT_FOUND` |
| 409 | `EMAIL_EXISTS` |
| 409 | `LAST_ADMIN` |
| 411 | `LENGTH_REQUIRED` |
| 413 | `PAYLOAD_TOO_LARGE` |
| 415 | `UNSUPPORTED_MEDIA_TYPE` |
| 422 | `VALIDATION_ERROR` |
| 429 | `RATE_LIMITED` |
| 429 | `TOO_MANY_ATTEMPTS` |
| 500 | `INTERNAL_ERROR` |
