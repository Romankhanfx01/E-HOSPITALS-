"""Phase 6.4 approvals migration.

Revision ID: 0036
Revises: 0035
"""

from pathlib import Path

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0036_phase6_approvals.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ehospital.approval_matrix;")
    op.execute("DROP TABLE IF EXISTS ehospital.approval_requests;")