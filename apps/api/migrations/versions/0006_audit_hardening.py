"""Audit-log hardening for AUD-002 (Phase 1.7).

Revision ID: 0006
Revises: 0005

Adds hash chaining and TRUNCATE protection on top of the 0002 append-only
trigger. The SQL companion is executed verbatim so the tamper-evidence logic
stays reviewable next to the migration. Downgrade is local-development only.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

SCRIPT = Path(__file__).with_name("0006_audit_hardening.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    """Local-development rollback only; shared data needs a human-approved backup."""
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_truncate ON ehospital.audit_logs")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_chain_insert ON ehospital.audit_logs")
    op.execute("DROP FUNCTION IF EXISTS ehospital.verify_audit_chain()")
    op.execute("DROP FUNCTION IF EXISTS ehospital.forbid_audit_truncate()")
    op.execute("DROP FUNCTION IF EXISTS ehospital.audit_chain_insert()")
    op.execute(
        "DROP FUNCTION IF EXISTS ehospital.audit_canonical_payload("
        "varchar, varchar, varchar, uuid, uuid, uuid, uuid, uuid, "
        "text, jsonb, jsonb, timestamptz)"
    )
    op.execute("ALTER TABLE ehospital.audit_logs DROP COLUMN IF EXISTS row_hash")
    op.execute("ALTER TABLE ehospital.audit_logs DROP COLUMN IF EXISTS prev_hash")
