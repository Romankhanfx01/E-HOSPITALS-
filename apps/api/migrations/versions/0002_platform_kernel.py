"""Platform kernel tables and audit append-only trigger.

Revision ID: 0002
Revises: 0001

Local development only for downgrade; destructive changes need approval in shared
environments.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SCRIPT = Path(__file__).with_name("0002_platform_kernel.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_mutation ON ehospital.audit_logs")
    op.execute("DROP TABLE IF EXISTS ehospital.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS ehospital.processed_events")
    op.execute("ALTER TABLE ehospital.outbox_events DROP COLUMN IF EXISTS correlation_id")
    op.execute("ALTER TABLE ehospital.outbox_events DROP COLUMN IF EXISTS branch_id")
    op.execute("ALTER TABLE ehospital.outbox_events DROP COLUMN IF EXISTS hospital_id")
    op.execute("ALTER TABLE ehospital.outbox_events DROP COLUMN IF EXISTS actor")
