"""Order composer permissions."""

from pathlib import Path

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0016_order_composer_permissions.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        "DELETE FROM ehospital.permissions WHERE code IN ('order:create', 'order:credit_override')"
    )
