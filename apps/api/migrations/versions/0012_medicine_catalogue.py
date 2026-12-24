"""Phase 2.4 medicine catalogue.

Revision ID: 0012
Revises: 0011
"""

from pathlib import Path

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0012_medicine_catalogue.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ehospital.medicine_branch_scope")
    op.execute("DROP TABLE IF EXISTS ehospital.medicines")
