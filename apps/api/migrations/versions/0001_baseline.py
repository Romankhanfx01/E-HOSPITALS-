"""Baseline schema from E-Hospital-PostgreSQL-Database-Schema-v1.0.sql.

Revision ID: 0001
Revises:
Create Date: 2026-12-18

This is the provided starter schema, verbatim. Later changes are new migrations;
never edit this revision. Downgrade is for local development only — destroying a
shared database requires explicit human approval and a verified backup.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

BASELINE_SQL = Path(__file__).resolve().parents[1] / "baseline.sql"


def upgrade() -> None:
    script = BASELINE_SQL.read_text(encoding="utf-8")
    # Alembic owns the transaction; the standalone script's BEGIN/COMMIT are removed.
    statements = [
        line for line in script.splitlines() if line.strip().upper() not in {"BEGIN;", "COMMIT;"}
    ]
    op.execute("\n".join(statements))


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS ehospital CASCADE")
    op.execute("DROP EXTENSION IF EXISTS pgcrypto")
