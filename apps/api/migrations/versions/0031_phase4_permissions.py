"""Phase 4 pharmacy permissions and RBAC grants.

Revision ID: 0031
Revises: 0030
"""

from pathlib import Path

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0031_phase4_permissions.sql")
CODES = (
    "pharmacy:stock_read",
    "pharmacy:stock_manage",
    "pharmacy:stock_approve",
    "pharmacy:purchase_read",
    "pharmacy:purchase_manage",
    "pharmacy:dispense_read",
    "pharmacy:dispense_manage",
    "pharmacy:dispense_verify",
    "pharmacy:sale_read",
    "pharmacy:sale_manage",
    "pharmacy:return_read",
    "pharmacy:return_manage",
    "pharmacy:controlled_read",
    "pharmacy:controlled_manage",
    "pharmacy:controlled_approve",
    "pharmacy:alert_read",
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
        """
    )
