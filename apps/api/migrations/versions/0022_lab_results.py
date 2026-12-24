"""Phase 3.4 laboratory results (LAB-001).

Revision ID: 0022
Revises: 0021
"""

from pathlib import Path

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0022_lab_results.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ehospital.ix_lab_result_items_result")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_lab_results_hospital_branch")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_lab_results_order_item")
    op.execute(
        "DELETE FROM ehospital.permissions "
        "WHERE code IN ('lab:result_read', 'lab:result_enter', "
        "'lab:result_verify', 'lab:result_amend')"
    )
    op.execute("ALTER TABLE ehospital.lab_result_items DROP COLUMN IF EXISTS updated_at")
    op.execute("ALTER TABLE ehospital.lab_result_items DROP COLUMN IF EXISTS created_at")
    op.execute("ALTER TABLE ehospital.lab_result_items DROP COLUMN IF EXISTS version")
    op.execute("ALTER TABLE ehospital.lab_results ALTER COLUMN hospital_id DROP NOT NULL")
    op.execute("ALTER TABLE ehospital.lab_results ALTER COLUMN branch_id DROP NOT NULL")
    op.execute("ALTER TABLE ehospital.lab_results DROP COLUMN IF EXISTS updated_at")
    op.execute("ALTER TABLE ehospital.lab_results DROP COLUMN IF EXISTS version")
    op.execute("ALTER TABLE ehospital.lab_results DROP COLUMN IF EXISTS branch_id")
    op.execute("ALTER TABLE ehospital.lab_results DROP COLUMN IF EXISTS hospital_id")
