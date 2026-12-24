"""Phase 2.5 prescription safety vertical slice."""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with open(__file__.replace(".py", ".sql"), encoding="utf-8") as f:
        op.execute(f.read())


def downgrade() -> None:
    raise NotImplementedError(
        "Prescription data is regulated and cannot be destructively downgraded"
    )
