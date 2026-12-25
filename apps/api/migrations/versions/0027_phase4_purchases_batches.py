"""Phase 4.2 pharmacy purchases, batches and alert configuration.

Revision ID: 0027
Revises: 0026
"""

from pathlib import Path

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0027_phase4_purchases_batches.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS ehospital.pharmacy_alerts;
        DROP TABLE IF EXISTS ehospital.pharmacy_alert_config;
        DROP TABLE IF EXISTS ehospital.pharmacy_purchase_items;
        DROP TABLE IF EXISTS ehospital.pharmacy_purchases;
        """
    )
