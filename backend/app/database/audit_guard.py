"""Database-level tamper resistance for audit_logs: rows can be inserted, never changed or removed.

The single permitted UPDATE is the foreign key's ON DELETE SET NULL (user_id: some id -> NULL, every other column
identical), so deleting a user keeps their history. Anything else raises.

Limits (documented in docs/event-catalogue.md): a database superuser/owner can drop the trigger; real immutability
also needs a least-privilege application role (no UPDATE/DELETE/TRIGGER/TRUNCATE on audit_logs)."""
from sqlalchemy import DDL, event

_SAME_ROW_EXCEPT_USER = ("OLD.user_id IS NOT NULL AND NEW.user_id IS NULL AND NEW.id = OLD.id "
                         "AND NEW.event_type = OLD.event_type AND NEW.created_at = OLD.created_at")

SQLITE_UP = [
    "CREATE TRIGGER IF NOT EXISTS audit_logs_no_update BEFORE UPDATE ON audit_logs "
    f"WHEN NOT ({_SAME_ROW_EXCEPT_USER} AND NEW.ip_address IS OLD.ip_address AND NEW.metadata IS OLD.metadata) "
    "BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END",
    "CREATE TRIGGER IF NOT EXISTS audit_logs_no_delete BEFORE DELETE ON audit_logs "
    "BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END",
]
SQLITE_DOWN = ["DROP TRIGGER IF EXISTS audit_logs_no_update", "DROP TRIGGER IF EXISTS audit_logs_no_delete"]

POSTGRES_UP = [
    """CREATE OR REPLACE FUNCTION audit_logs_guard() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND """ + _SAME_ROW_EXCEPT_USER + """
     AND NEW.ip_address IS NOT DISTINCT FROM OLD.ip_address
     AND NEW.metadata::text IS NOT DISTINCT FROM OLD.metadata::text THEN
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'audit_logs is append-only';
END;
$$ LANGUAGE plpgsql""",
    "CREATE TRIGGER audit_logs_guard BEFORE UPDATE OR DELETE ON audit_logs "
    "FOR EACH ROW EXECUTE FUNCTION audit_logs_guard()",
    "CREATE OR REPLACE FUNCTION audit_logs_no_truncate() RETURNS trigger AS $$ "
    "BEGIN RAISE EXCEPTION 'audit_logs is append-only'; END; $$ LANGUAGE plpgsql",
    "CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs "
    "FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_no_truncate()",
]
POSTGRES_DOWN = ["DROP TRIGGER IF EXISTS audit_logs_no_truncate ON audit_logs",
                 "DROP TRIGGER IF EXISTS audit_logs_guard ON audit_logs",
                 "DROP FUNCTION IF EXISTS audit_logs_no_truncate()", "DROP FUNCTION IF EXISTS audit_logs_guard()"]


def statements(dialect: str, up: bool) -> list[str]:
    if dialect == "sqlite":
        return SQLITE_UP if up else SQLITE_DOWN
    if dialect == "postgresql":
        return POSTGRES_UP if up else POSTGRES_DOWN
    raise NotImplementedError(f"audit guard not implemented for {dialect}")


def install_on_create(table) -> None:
    """Also install the guard whenever the table is created from metadata (tests, fresh dev databases)."""
    for dialect in ("sqlite", "postgresql"):
        for stmt in statements(dialect, True):
            event.listen(table, "after_create", DDL(stmt).execute_if(dialect=dialect))
