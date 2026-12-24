"""Phase 3 completion: result flags, amendments, alerts and PDF reports.

Revision ID: 0025
Revises: 0024
"""

from pathlib import Path

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0025_lab_reporting_and_safety.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        "DROP TABLE IF EXISTS ehospital.lab_notifications, "
        "ehospital.lab_critical_alert_deliveries, ehospital.lab_reports"
    )
    op.execute(
        "ALTER TABLE ehospital.lab_result_items "
        "DROP COLUMN IF EXISTS delta_previous_result_id, "
        "DROP COLUMN IF EXISTS delta_previous_value, "
        "DROP COLUMN IF EXISTS delta_flag, "
        "DROP COLUMN IF EXISTS reference_range_text, "
        "DROP COLUMN IF EXISTS critical_high, "
        "DROP COLUMN IF EXISTS critical_low, "
        "DROP COLUMN IF EXISTS reference_range_high, "
        "DROP COLUMN IF EXISTS reference_range_low, "
        "DROP COLUMN IF EXISTS reference_range_id"
    )
    op.execute(
        "ALTER TABLE ehospital.lab_results "
        "DROP COLUMN IF EXISTS published_at, "
        "DROP COLUMN IF EXISTS ordering_doctor_id, "
        "DROP COLUMN IF EXISTS amended_from_result_id, "
        "DROP COLUMN IF EXISTS amendment_reason"
    )
    op.execute("ALTER TABLE ehospital.lab_parameters DROP COLUMN IF EXISTS delta_check_pct")
    op.execute(
        "DELETE FROM ehospital.permissions WHERE code IN "
        "('lab:publish_read', 'lab:report_read', 'lab:notification_read', "
        "'lab:critical_escalation_read')"
    )
