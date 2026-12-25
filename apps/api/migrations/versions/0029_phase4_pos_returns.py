"""Phase 4.4/4.5 pharmacy POS and returns.

Revision ID: 0029
Revises: 0028
"""

from pathlib import Path

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0029_phase4_pos_returns.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_pharmacy_sale_items_immutable ON ehospital.pharmacy_sale_items;
        DROP TABLE IF EXISTS ehospital.sales_returns;
        DROP TABLE IF EXISTS ehospital.pharmacy_sale_items;
        DROP TABLE IF EXISTS ehospital.pharmacy_sales;
        """
    )
