"""Phase 4.1 medicine stock ledger (PHAR-001, PHAR-002, PHAR-006).

Revision ID: 0026
Revises: 0025
"""

from pathlib import Path

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0026_phase4_stock_ledger.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_stock_transactions_immutable ON ehospital.stock_transactions;
        ALTER TABLE ehospital.stock_transactions
          DROP CONSTRAINT IF EXISTS stock_transactions_nonzero_direction,
          DROP COLUMN IF EXISTS approved_by,
          DROP COLUMN IF EXISTS linked_transaction_id;
        DROP INDEX IF EXISTS ehospital.ix_stock_transactions_batch;
        DROP INDEX IF EXISTS ehospital.ix_medicine_batches_fefo;
        ALTER TABLE ehospital.medicine_batches
          DROP CONSTRAINT IF EXISTS medicine_batches_status_check,
          DROP COLUMN IF EXISTS hospital_id,
          DROP COLUMN IF EXISTS quarantine_reason,
          DROP COLUMN IF EXISTS version,
          DROP COLUMN IF EXISTS created_at,
          DROP COLUMN IF EXISTS created_by,
          DROP COLUMN IF EXISTS updated_at,
          DROP COLUMN IF EXISTS updated_by;
        ALTER TABLE ehospital.medicines
          DROP CONSTRAINT IF EXISTS medicines_substitution_gate,
          DROP COLUMN IF EXISTS unit_id,
          DROP COLUMN IF EXISTS storage_class,
          DROP COLUMN IF EXISTS prescription_only,
          DROP COLUMN IF EXISTS controlled,
          DROP COLUMN IF EXISTS substitution_enabled;
        DROP TABLE IF EXISTS ehospital.medicine_units;
        """
    )
