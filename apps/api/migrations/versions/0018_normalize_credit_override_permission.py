"""Normalize the credit override permission code to the domain format."""

from pathlib import Path

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0018_normalize_credit_override_permission.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    raise NotImplementedError(
        "Permission code normalization is intentionally irreversible; "
        "role grants and audit records retain the normalized code"
    )
