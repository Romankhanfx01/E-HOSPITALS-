"""Phase 4.6 controlled-drug register.

Revision ID: 0030
Revises: 0029
"""

from pathlib import Path

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0030_phase4_controlled_drugs.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_controlled_drug_register_immutable
          ON ehospital.controlled_drug_register;
        DROP TABLE IF EXISTS ehospital.controlled_drug_register;
        """
    )
