"""Phase 6.1 charge capture migration.

Revision ID: 0033
Revises: 0032
"""

from pathlib import Path

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0033_phase6_charge_capture.sql")
CODES = (
    "billing:read",
    "billing:manage",
)


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    codes = ", ".join(f"'{code}'" for code in CODES)
    op.execute(
        f"""
        DELETE FROM ehospital.role_permissions
        WHERE permission_id IN (
            SELECT permission_id FROM ehospital.permissions WHERE code IN ({codes})
        );
        DELETE FROM ehospital.permissions WHERE code IN ({codes});
        DROP TABLE IF EXISTS ehospital.charge_events;
        """
    )