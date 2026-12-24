"""OPD visits and queue tokens (Phase 2.2).

Revision ID: 0010
Revises: 0009
"""

from pathlib import Path

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0010_opd_visits_tokens.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ehospital.opd_tokens")
    op.execute("DROP TABLE IF EXISTS ehospital.patient_visits")
