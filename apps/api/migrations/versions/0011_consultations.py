"""Consultation vertical slice (Phase 2.3).

Revision ID: 0011
Revises: 0010
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0011_consultations.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        "DROP TABLE IF EXISTS ehospital.consultation_addenda, ehospital.diagnoses, ehospital.vital_signs, ehospital.consultations"  # noqa: E501
    )
