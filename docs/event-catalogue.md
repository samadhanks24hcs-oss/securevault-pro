# Security event catalogue

_Generated from `backend/app/core/events.py`. Do not edit by hand; run `python -m app.scripts.generate_event_docs`._

| Event | Severity | On security view | Description | `user_id` means | Metadata keys |
|---|---|---|---|---|---|
| `USER_REGISTERED` | info | no | A new account was created (public registration or the admin bootstrap command). | The user the event is about | `role`, `via` |
| `LOGIN_SUCCESS` | info | no | A user signed in and a new session was created. | The user the event is about | none |
| `LOGIN_FAILED` | warning | yes | A sign-in (or a password re-check) failed: wrong credentials, or a suspended account. | The matching account, if the email exists | `email`, `reason` |
| `LOGOUT` | info | no | A user signed out and the session was revoked. | The user the event is about | none |
| `PASSWORD_CHANGED` | notice | yes | A signed-in user changed their password. Other sessions were revoked. | The user the event is about | `other_sessions_revoked` |
| `PASSWORD_RESET_REQUESTED` | notice | yes | A password-reset link was generated for an existing account. | The user the event is about | none |
| `PASSWORD_RESET_COMPLETED` | notice | yes | A password was reset with a valid token. All sessions were revoked. | The user the event is about | `sessions_revoked` |
| `SESSION_REVOKED` | notice | yes | One or more sessions were ended by their owner or by an administrator. | The user (or administrator) who revoked the session(s) | `by`, `count`, `scope`, `session_id`, `target_user_id` |
| `ACCOUNT_SUSPENDED` | warning | yes | An administrator suspended an account. Its sessions were revoked. | The administrator who performed the action | `reason`, `sessions_revoked`, `target_user_id` |
| `ACCOUNT_REACTIVATED` | notice | yes | An administrator reactivated a suspended account. | The administrator who performed the action | `reason`, `target_user_id` |
| `ROLE_CHANGED` | warning | yes | An administrator changed a user's role. The target's sessions were revoked. | The administrator who performed the action | `from`, `sessions_revoked`, `target_user_id`, `to` |
| `UNAUTHORIZED_ACCESS_ATTEMPT` | critical | yes | A signed-in user requested something their role does not permit. | The user who made the forbidden request | `method`, `path`, `required`, `role` |
| `AUDIT_EXPORTED` | notice | yes | An administrator exported audit-log records. | The administrator who performed the action | `format`, `rows`, `truncated` |

## Rules the recorder enforces

- **Allow-listed metadata.** An event may only carry the keys listed above. Anything else raises an error in code,
  so a new field (or a secret) cannot reach the log by accident.
- **Values** are strings, numbers, booleans or null. Strings have control characters removed and are cut at 255
  characters (paths and emails are attacker-influenced; this stops log forging).
- **Never recorded:** passwords, password hashes, session identifiers, CSRF tokens, reset tokens.
- **One writer.** Rows are created only by `app/services/audit_service.py`, inside the same database transaction as
  the action they describe, so an action and its audit row commit or roll back together.

## Tamper resistance and its limits

`audit_logs` is append-only. Database triggers (SQLite and PostgreSQL) reject every `UPDATE` and `DELETE`, except the
foreign key's own `ON DELETE SET NULL` (`user_id` becomes NULL, nothing else changes) so deleting a user keeps their
history. PostgreSQL also blocks `TRUNCATE`. The ORM refuses updates and deletes as a second layer. The admin API has
no write routes for audit logs.

What this does **not** do: a database owner or superuser can drop the triggers. For real immutability, run the
application as a least-privilege role. Example for PostgreSQL:

```sql
REVOKE UPDATE, DELETE, TRUNCATE, TRIGGER ON audit_logs FROM securevault_app;
GRANT SELECT, INSERT ON audit_logs TO securevault_app;
```

There is no cryptographic hash chain, so a privileged attacker who edits the database directly would not be detected
by the application. Retention (purging old rows) is deliberately not implemented; it would require a reviewed
migration.

On SQLite, a migration that rebuilds `audit_logs` drops its triggers. Re-run the statements from
`app/database/audit_guard.py` after any such migration.

## Exports

`GET /api/v1/admin/audit-logs/export` returns CSV (UTF-8 with BOM), honours the same filters as the audit-log view,
and is capped at 10,000 rows (`X-Export-Truncated: true` when capped). Cells beginning with `=`, `+`, `-`, `@`, tab or
carriage return are prefixed with an apostrophe to prevent spreadsheet formula injection. Every export is itself
recorded as `AUDIT_EXPORTED`.
