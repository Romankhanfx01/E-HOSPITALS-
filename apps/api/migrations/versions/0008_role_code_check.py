"""Role code format CHECK constraint (Phase 1 hardening).

Revision ID: 0008
Revises: 0007

Role codes map to the ``RoleName`` value object (lowercase letters and
underscores only). The constraint keeps reference data aligned with that value
object so an invalid role row cannot turn authentication into a server error.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

SCRIPT = Path(__file__).with_name("0008_role_code_check.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("ALTER TABLE ehospital.roles DROP CONSTRAINT IF EXISTS ck_roles_code_format")
