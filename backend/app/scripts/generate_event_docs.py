"""Regenerates docs/event-catalogue.md from app/core/events.py.  Usage (from backend/):
    python -m app.scripts.generate_event_docs
A test fails if the committed file is out of date."""
from pathlib import Path

from app.core.events import CATALOGUE

DOC = Path(__file__).resolve().parents[3] / "docs" / "event-catalogue.md"

STATIC_TAIL = """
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
"""


def render() -> str:
    out = ["# Security event catalogue", "",
           "_Generated from `backend/app/core/events.py`. Do not edit by hand; run "
           "`python -m app.scripts.generate_event_docs`._", "",
           "| Event | Severity | On security view | Description | `user_id` means | Metadata keys |",
           "|---|---|---|---|---|---|"]
    for event, s in CATALOGUE.items():
        keys = ", ".join(f"`{k}`" for k in sorted(s.metadata)) or "none"
        out.append(f"| `{event.value}` | {s.severity} | {'yes' if s.security_relevant else 'no'} | "
                   f"{s.description} | {s.actor} | {keys} |")
    return "\n".join(out) + "\n" + STATIC_TAIL


if __name__ == "__main__":
    DOC.parent.mkdir(exist_ok=True)
    DOC.write_text(render(), encoding="utf-8")
    print(f"Wrote {DOC}")
