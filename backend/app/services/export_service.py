import csv
import io

from app.models import AuditLog

MAX_EXPORT_ROWS = 10_000
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
COLUMNS = ["id", "created_at_utc", "event_type", "user_id", "user_email", "ip_address", "metadata_json"]


def csv_safe(value) -> str:
    """Neutralise spreadsheet formula injection: a cell that starts with = + - @ (or tab/CR) is prefixed with an
    apostrophe so Excel/Sheets treat it as text. Applied to every cell."""
    s = "" if value is None else str(value)
    return "'" + s if s.startswith(_FORMULA_PREFIXES) else s


def audit_csv(rows: list[tuple[AuditLog, str | None]]) -> str:
    import json
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(COLUMNS)
    for a, email in rows:
        meta = json.dumps(a.event_metadata, sort_keys=True, ensure_ascii=False) if a.event_metadata else ""
        w.writerow([csv_safe(x) for x in (a.id, a.created_at.isoformat(), a.event_type, a.user_id, email,
                                          a.ip_address, meta)])
    return "\ufeff" + buf.getvalue()  # BOM so Excel reads UTF-8 correctly
