"""Patient search performance indexes (Phase 1).

Revision ID: 0007
Revises: 0006

Adds trigram GIN indexes for the wildcard patient-search predicates and a
btree index for mobile-last4 equality so PostgreSQL can serve the documented
ten-year retention scale within the <= 2 second patient-search budget.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

SCRIPT = Path(__file__).with_name("0007_search_indexes.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    """Local-development rollback only; the pg_trgm extension may be shared."""
    op.execute("DROP INDEX IF EXISTS ehospital.ix_patient_identifiers_mrn_trgm")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_patients_mobile_last4")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_patients_father_name_trgm")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_patients_mrn_trgm")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_patients_full_name_trgm")
