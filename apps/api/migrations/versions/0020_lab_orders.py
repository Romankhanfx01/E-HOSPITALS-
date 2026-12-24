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
    op.execute("DROP TABLE IF EXISTS ehospital.lab_order_items")
    op.execute("DROP TABLE IF EXISTS ehospital.lab_orders")
