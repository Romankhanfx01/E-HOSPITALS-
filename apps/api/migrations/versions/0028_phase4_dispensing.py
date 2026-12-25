"""Phase 4.3 dispensing and partial-fill records.

Revision ID: 0028
Revises: 0027
"""

from pathlib import Path

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0028_phase4_dispensing.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_dispensing_items_immutable ON ehospital.dispensing_items;
        DROP TRIGGER IF EXISTS trg_dispensings_immutable ON ehospital.dispensings;
        DROP INDEX IF EXISTS ehospital.ix_dispensing_items_prescription_item;
        ALTER TABLE ehospital.dispensing_items
          DROP CONSTRAINT IF EXISTS dispensing_items_substitution_gate,
          DROP COLUMN IF EXISTS medicine_id,
          DROP COLUMN IF EXISTS fefo_rank,
          DROP COLUMN IF EXISTS substitution_enabled;
        ALTER TABLE ehospital.dispensings
          DROP CONSTRAINT IF EXISTS dispensings_allergy_override_check,
          DROP CONSTRAINT IF EXISTS dispensings_status_check,
          DROP COLUMN IF EXISTS hospital_id,
          DROP COLUMN IF EXISTS patient_id,
          DROP COLUMN IF EXISTS verified_by,
          DROP COLUMN IF EXISTS verified_at,
          DROP COLUMN IF EXISTS allergy_override_reason,
          DROP COLUMN IF EXISTS fefo_override_reason;
        """
    )
