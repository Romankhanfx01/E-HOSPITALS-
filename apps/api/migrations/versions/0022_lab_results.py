"""Phase 3.4 laboratory results (LAB-001).

Revision ID: 0022
Revises: 0021
"""

from pathlib import Path

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0022_lab_results.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ehospital.lab_result_items")
    op.execute("DROP TABLE IF EXISTS ehospital.lab_results")
