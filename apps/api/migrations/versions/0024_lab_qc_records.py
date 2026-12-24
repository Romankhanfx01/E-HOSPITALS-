"""Phase 3.6 laboratory quality-control records (LAB-010).

Revision ID: 0024
Revises: 0023
"""

from pathlib import Path

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0024_lab_qc_records.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ehospital.lab_qc_records")
