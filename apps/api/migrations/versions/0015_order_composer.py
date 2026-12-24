"""Order composer persistence."""

from pathlib import Path

from alembic import op

revision = "0015"
down_revision = "0013"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0015_order_composer.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    # Orders are regulated clinical/financial records. This migration is intentionally
    # irreversible; destructive data removal requires an explicit approved procedure.
    raise RuntimeError(
        "0015 downgrade is intentionally blocked: orders are retained records; "
        "use the approved archival procedure before any schema rollback"
    )
