"""Phase 3.3 laboratory samples (LAB-001).

Revision ID: 0021
Revises: 0020
"""

from pathlib import Path

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0021_lab_samples.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ehospital.ix_lab_samples_order_item")
    op.execute(
        "DELETE FROM ehospital.permissions WHERE code IN ('lab:sample_read', 'lab:sample_manage')"
    )
    op.execute("ALTER TABLE ehospital.lab_samples DROP COLUMN IF EXISTS updated_at")
    op.execute("ALTER TABLE ehospital.lab_samples DROP COLUMN IF EXISTS created_at")
    op.execute("ALTER TABLE ehospital.lab_samples DROP COLUMN IF EXISTS version")
