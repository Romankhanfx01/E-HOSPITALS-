"""Phase 5 radiology records and permissions.

Revision ID: 0032
Revises: 0031
"""

from pathlib import Path

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0032_phase5_radiology.sql")
CODES = (
    "radiology:read",
    "radiology:manage",
    "radiology:report",
    "radiology:refund",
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
        DROP TABLE IF EXISTS ehospital.radiology_records;
        """
    )
