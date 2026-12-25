"""Phase 6.2 invoices migration.

Revision ID: 0034
Revises: 0033
"""

from pathlib import Path

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0034_phase6_invoices.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ehospital.invoice_items;")
    op.execute("DROP TABLE IF EXISTS ehospital.invoices;")