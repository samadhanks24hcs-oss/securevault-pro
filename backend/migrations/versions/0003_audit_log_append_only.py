"""audit_logs becomes append-only (database triggers)

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-20

NOTE for future migrations: on SQLite, batch operations rebuild the table and silently drop its triggers.
Any migration that alters audit_logs must re-run the statements from app.database.audit_guard afterwards.
"""
from alembic import op

from app.database import audit_guard

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for stmt in audit_guard.statements(op.get_bind().dialect.name, up=True):
        op.execute(stmt)


def downgrade() -> None:
    for stmt in audit_guard.statements(op.get_bind().dialect.name, up=False):
        op.execute(stmt)
