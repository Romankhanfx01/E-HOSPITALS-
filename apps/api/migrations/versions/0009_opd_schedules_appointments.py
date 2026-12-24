"""OPD schedules and appointments (Phase 2.1).
Revision ID: 0009
Revises: 0008
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None
SCRIPT = Path(__file__).with_name("0009_opd_schedules_appointments.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    # These tables predate this migration and are referenced by Phase 1 data;
    # downgrade only removes columns introduced by 0009.
    op.execute(
        "ALTER TABLE ehospital.appointments "
        "DROP COLUMN IF EXISTS appointment_no, DROP COLUMN IF EXISTS scheduled_at, "
        "DROP COLUMN IF EXISTS source, DROP COLUMN IF EXISTS cancellation_reason, "
        "DROP COLUMN IF EXISTS no_show_reason, DROP COLUMN IF EXISTS overbooked, "
        "DROP COLUMN IF EXISTS overbooking_reason, DROP COLUMN IF EXISTS affected_by_leave, "
        "DROP COLUMN IF EXISTS version, DROP COLUMN IF EXISTS updated_by"
    )
    op.execute("DROP INDEX IF EXISTS ehospital.ux_appointments_hospital_number")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_appointments_scope_date")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_appointments_patient")
    op.execute(
        "ALTER TABLE ehospital.doctor_leaves "
        "DROP COLUMN IF EXISTS hospital_id, DROP COLUMN IF EXISTS branch_id, "
        "DROP COLUMN IF EXISTS starts_at, DROP COLUMN IF EXISTS ends_at, "
        "DROP COLUMN IF EXISTS status, DROP COLUMN IF EXISTS version"
    )
    op.execute("DROP INDEX IF EXISTS ehospital.ix_doctor_leaves_scope_interval")
    op.execute(
        "ALTER TABLE ehospital.doctor_schedules "
        "DROP COLUMN IF EXISTS hospital_id, DROP COLUMN IF EXISTS slot_duration_minutes, "
        "DROP COLUMN IF EXISTS maximum_patients, DROP COLUMN IF EXISTS active, "
        "DROP COLUMN IF EXISTS version, DROP COLUMN IF EXISTS created_at, "
        "DROP COLUMN IF EXISTS created_by, DROP COLUMN IF EXISTS updated_at, "
        "DROP COLUMN IF EXISTS updated_by"
    )
    op.execute("DROP INDEX IF EXISTS ehospital.ix_doctor_schedules_lookup")
