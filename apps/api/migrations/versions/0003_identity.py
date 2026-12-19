"""Identity extensions: session, login history, MFA and extended user fields.

Revision ID: 0003
Revises: 0002

The baseline already defines users, roles, permissions, user_roles,
role_permissions and departments. This migration adds only the fields the
authentication flows need plus the session/login-history/user-department
tables. No patient data is created.

Downgrade is local-development only.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SCRIPT = Path(__file__).with_name("0003_identity.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    # Local development only. Remove seeded permissions before restoring constraints.
    op.execute("DELETE FROM ehospital.role_permissions")
    op.execute("DELETE FROM ehospital.permissions")
    op.execute("DROP TABLE IF EXISTS ehospital.user_departments")
    op.execute("DROP TABLE IF EXISTS ehospital.login_history")
    op.execute("DROP TABLE IF EXISTS ehospital.sessions")
    op.execute("ALTER TABLE ehospital.roles DROP COLUMN IF EXISTS is_system_role")
    op.execute("ALTER TABLE ehospital.users DROP COLUMN IF EXISTS failed_login_attempts")
    op.execute("ALTER TABLE ehospital.users DROP COLUMN IF EXISTS totp_enrolled_at")
    op.execute("ALTER TABLE ehospital.users DROP COLUMN IF EXISTS totp_secret")
    op.execute("ALTER TABLE ehospital.users DROP COLUMN IF EXISTS branch_id")
    op.execute("ALTER TABLE ehospital.users DROP COLUMN IF EXISTS full_name")
    op.execute("ALTER TABLE ehospital.users DROP COLUMN IF EXISTS must_change_password")
