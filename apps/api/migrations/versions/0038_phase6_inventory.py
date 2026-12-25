"""Phase 6.6 inventory / procurement migration.

Revision ID: 0038
Revises: 0037
"""

from pathlib import Path

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0038_phase6_inventory.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ehospital.goods_receipt_items;")
    op.execute("DROP TABLE IF EXISTS ehospital.goods_receipts;")
    op.execute("DROP TABLE IF EXISTS ehospital.suppliers;")
