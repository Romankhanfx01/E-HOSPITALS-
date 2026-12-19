"""Organization & Admin master-data extensions (Phase 1.4).

Revision ID: 0004
Revises: 0003

Extends the baseline hospitals, departments, staff, doctors, service_catalog and
service_prices tables and adds hospital_settings_history and doctor_leaves.
Downgrade is local-development only.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

SCRIPT = Path(__file__).with_name("0004_organization.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ehospital.doctor_leaves")
    op.execute("DROP TABLE IF EXISTS ehospital.hospital_settings_history")
    op.execute("DROP INDEX IF EXISTS ehospital.ux_service_prices_current")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_service_prices_lookup")
    op.execute("ALTER TABLE ehospital.service_prices DROP COLUMN IF EXISTS created_at")
    op.execute("ALTER TABLE ehospital.service_prices DROP COLUMN IF EXISTS created_by")
    op.execute("ALTER TABLE ehospital.service_prices DROP COLUMN IF EXISTS change_reason")
    op.execute(
        "ALTER TABLE ehospital.service_prices "
        "DROP CONSTRAINT IF EXISTS service_prices_effective_window_check"
    )
    op.execute("ALTER TABLE ehospital.service_catalog DROP COLUMN IF EXISTS updated_at")
    op.execute("ALTER TABLE ehospital.service_catalog DROP COLUMN IF EXISTS created_at")
    op.execute("ALTER TABLE ehospital.service_catalog DROP COLUMN IF EXISTS tax_applicable")
    op.execute("ALTER TABLE ehospital.service_catalog DROP COLUMN IF EXISTS description")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_doctors_expiry")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_doctors_hospital")
    for col in (
        "updated_at",
        "status",
        "credential_alert_days",
        "consultation_fee",
        "branch_id",
        "hospital_id",
    ):
        op.execute(f"ALTER TABLE ehospital.doctors DROP COLUMN IF EXISTS {col}")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_staff_department")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_staff_cnic_hash")
    for col in (
        "cnic_last4",
        "cnic_search_hash",
        "cnic_encrypted",
        "joining_date",
        "designation",
        "email",
        "branch_id",
    ):
        op.execute(f"ALTER TABLE ehospital.staff DROP COLUMN IF EXISTS {col}")
    for col in ("operating_hours", "opd_days", "head_user_id"):
        op.execute(f"ALTER TABLE ehospital.departments DROP COLUMN IF EXISTS {col}")
    for col in (
        "settings_version",
        "settings",
        "licence_no",
        "registration_no",
        "logo_url",
        "website",
        "email",
        "phone",
        "address",
    ):
        op.execute(f"ALTER TABLE ehospital.hospitals DROP COLUMN IF EXISTS {col}")
