"""Phase 2 closure permissions, medicine columns and idempotency binding."""

from pathlib import Path

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0017_phase2_closure.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    raise NotImplementedError(
        "Phase 2 closure migration is intentionally irreversible; "
        "audit and idempotency records are retained"
    )
