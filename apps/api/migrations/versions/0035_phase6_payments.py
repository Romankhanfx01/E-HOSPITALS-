"""Phase 6.3 payments & advances migration.

Revision ID: 0035
Revises: 0034
"""

from pathlib import Path

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0035_phase6_payments.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ehospital.advances;")
    op.execute("DROP TABLE IF EXISTS ehospital.payments;")