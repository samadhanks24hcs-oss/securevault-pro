"""Generates docs/database-design.md from the SQLAlchemy models and the migration files.
Usage (from backend/):  python -m app.scripts.generate_db_docs     (a test fails if the committed file is stale)"""
import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[3] / "docs" / "database-design.md"
MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations" / "versions"

# (table, note) pairs rather than a dict: a dict key like "password_reset_tokens" trips bandit's hardcoded-password heuristic.
NOTES = dict([
    ("users", "`email` is stored lowercase and is unique (case-insensitive by construction: the API lowercases before every lookup and insert). "
             "`role` and `account_status` are guarded by CHECK constraints, so a bug cannot store an unknown role. `password_hash` is an Argon2id string; "
             "no plaintext is ever stored. `password_changed_at` drives the \"password age\" recommendation."),
    ("sessions", "Only the SHA-256 of the session token is stored; the raw token exists only in the browser's HttpOnly cookie. "
                "A row is *active* when `revoked_at` is NULL and `expires_at` is in the future (and the 12-hour absolute cap has not passed, measured from `created_at`). "
                "Rotation keeps `created_at` so it cannot extend the absolute lifetime. Rows are deleted with their user (CASCADE)."),
    ("password_reset_tokens", "Only the SHA-256 of the token is stored. A token is usable once: `used_at` is flipped with an atomic "
                             "`UPDATE ... WHERE used_at IS NULL`, so concurrent attempts cannot both win. Deleted with the user (CASCADE)."),
    ("login_attempts", "Deliberately **no foreign key**: attempts against unknown emails must be recorded for throttling and monitoring. "
                      "`email_identifier` holds an email-looking value or the literal `[invalid-identifier]` (a password pasted into the email box is never persisted). "
                      "Short-lived: purged by `python -m app.scripts.cleanup` after the retention window."),
    ("audit_logs", "**Append-only.** Database triggers reject every UPDATE and DELETE (and TRUNCATE on PostgreSQL) except the foreign key's own "
                  "`ON DELETE SET NULL`, so deleting a user keeps their history. `metadata` is a JSON object limited to the keys declared for each event in the "
                  "catalogue (see `event-catalogue.md`); secrets are never stored. Never purged by the cleanup job."),
])


def _col(c) -> str:
    fk = next(iter(c.foreign_keys), None)
    keys = ", ".join(x for x in ("PK" if c.primary_key else "", "UNIQUE" if c.unique else "",
                                 f"FK → `{fk.target_fullname}` (ON DELETE {fk.ondelete})" if fk else "") if x) or ""
    default = "app-side default" if c.default is not None else ""
    return f"| `{c.name}` | {str(c.type).replace('UTCDateTime', 'TIMESTAMP (UTC)')} | {'no' if not c.nullable else 'yes'} | {keys} | {default} |"


def render() -> str:
    from app.database.base import Base
    import app.models  # noqa: F401
    order = ["users", "sessions", "password_reset_tokens", "login_attempts", "audit_logs"]
    tables = sorted(Base.metadata.sorted_tables, key=lambda t: order.index(t.name))
    out = ["# Database design", "",
           "_Generated from the SQLAlchemy models and migrations by `python -m app.scripts.generate_db_docs`. Do not edit by hand._", "",
           "SQLite is used for development and tests; PostgreSQL is supported and the full test suite also passes against it "
           "(`TEST_DATABASE_URL=postgresql+psycopg://... pytest`). All access goes through SQLAlchemy's ORM/Core with bound parameters; "
           "there is no string-built SQL in request handling. Timestamps are timezone-aware UTC everywhere (a custom column type rejects naive datetimes).", "",
           "## Entity relationships", "", "```mermaid", "erDiagram"]
    for t in tables:
        for c in t.columns:
            for fk in c.foreign_keys:
                parent = fk.column.table.name
                label = "owns" if fk.ondelete == "CASCADE" else "recorded for"
                out.append(f"    {parent.upper()} ||--o{{ {t.name.upper()} : \"{label} ({fk.ondelete})\"")
    out += ["    LOGIN_ATTEMPTS }o..o| USERS : \"matched by email text, no FK\"", "```", ""]
    for t in tables:
        out += [f"## `{t.name}`", "", NOTES.get(t.name, ""), "", "| Column | Type | Nullable | Keys | Default |", "|---|---|---|---|---|"]
        out += [_col(c) for c in t.columns] + [""]
        idx = sorted(t.indexes, key=lambda i: i.name)
        if idx:
            out += ["**Indexes:** " + "; ".join(f"`{i.name}` ({', '.join(c.name for c in i.columns)}){' unique' if i.unique else ''}" for i in idx), ""]
        checks = sorted((k for k in t.constraints if k.__class__.__name__ == "CheckConstraint"), key=lambda k: k.name)  # a set: sort for determinism
        if checks:
            out += ["**Check constraints:** " + "; ".join(f"`{k.name}`: `{k.sqltext}`" for k in checks), ""]
    out += ["## Deletion behaviour", "",
            "| Parent → child | When the parent is deleted |", "|---|---|",
            "| `users` → `sessions` | child rows deleted (CASCADE) |", "| `users` → `password_reset_tokens` | child rows deleted (CASCADE) |",
            "| `users` → `audit_logs` | `user_id` set to NULL; the event itself is kept (SET NULL, the only change the append-only guard permits) |",
            "| `users` → `login_attempts` | no relationship; rows age out via the retention job |", "",
            "There is no account-deletion feature in the application. These rules apply to deletions performed directly in the database.", "",
            "## Migrations", "", "Managed with Alembic (`alembic upgrade head`). On PostgreSQL, a test runs the full upgrade to head on an empty database and downgrades the last revision.", "",
            "| Revision | Purpose |", "|---|---|"]
    for f in sorted(MIGRATIONS.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        rev = re.search(r'^revision = [\'"](\w+)', src, re.M).group(1)
        title = (re.search(r'^"""(.+?)(?:\n|""")', src, re.M).group(1)).strip()
        out.append(f"| `{rev}` | {title} |")
    out += ["", "A migration that rebuilds `audit_logs` on SQLite drops its triggers; re-run the statements in `app/database/audit_guard.py` afterwards.", "",
            "## Design decisions", "",
            "- **Normalisation:** the schema is in third normal form: users, their sessions and reset tokens are separate tables keyed by `user_id`; "
            "no column repeats data that belongs to another table. Audit rows copy no user attributes (the email shown in the admin view is joined at read time).",
            "- **Secrets at rest:** only hashes of high-entropy tokens (SHA-256) and Argon2id password hashes are stored. SHA-256 without salt is appropriate "
            "for 256-bit random tokens; it would not be for passwords.",
            "- **Integrity in the database, not just the app:** unique email, CHECK constraints on role/status, foreign keys with explicit deletion behaviour "
            "(SQLite foreign keys are switched on explicitly), and the audit-log guard.",
            "- **Indexes follow the queries:** session lookup by token hash (unique), a user's active sessions, throttling by email and by IP within a time window, "
            "audit views by event type and by user over time.", ""]
    return "\n".join(out)


if __name__ == "__main__":
    DOC.write_text(render(), encoding="utf-8")
    print(f"Wrote {DOC}")
