"""Phase 3.1 laboratory catalogue (LAB-001).

Revision ID: 0019
Revises: 0018
"""

from pathlib import Path

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0019_lab_catalogue.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    # Permission catalogue rows are retained like migration 0012: role_permissions
    # references them with ON DELETE RESTRICT, and baseline lab columns may hold data.
    op.execute("DROP TABLE IF EXISTS ehospital.lab_catalogue_imports")
    op.execute("DROP TABLE IF EXISTS ehospital.lab_profile_items")
    op.execute("DROP TABLE IF EXISTS ehospital.lab_profiles")
    op.execute("DROP INDEX IF EXISTS ehospital.uq_reference_ranges_active_band")
