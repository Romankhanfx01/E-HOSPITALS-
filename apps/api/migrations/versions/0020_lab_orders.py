"""Phase 3.2 laboratory orders (LAB-001).

Revision ID: 0020
Revises: 0019
"""

from pathlib import Path

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0020_lab_orders.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ehospital.ix_lab_orders_visit")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_lab_orders_hospital_branch")
    op.execute(
        "DELETE FROM ehospital.permissions WHERE code IN ('lab:order_read', 'lab:order_manage')"
    )
    op.execute(
        "ALTER TABLE ehospital.lab_orders "
        "ALTER COLUMN hospital_id DROP NOT NULL, "
        "ALTER COLUMN branch_id DROP NOT NULL"
    )
    op.execute("ALTER TABLE ehospital.lab_orders DROP COLUMN IF EXISTS version")
    op.execute("ALTER TABLE ehospital.lab_orders DROP COLUMN IF EXISTS branch_id")
    op.execute("ALTER TABLE ehospital.lab_orders DROP COLUMN IF EXISTS hospital_id")
