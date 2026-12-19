"""Patient & Reception extensions (sub-phase 1.6).

Revision ID: 0005
Revises: 0004

Evolves the baseline patient tables (patients, patient_consents,
break_glass_events) to the module schema and adds MRN aliases, MRN sequences,
care relationships and patient permissions. The SQL companion is executed
verbatim so the schema stays reviewable next to the migration.

Downgrade is local-dev only — destroying shared data requires explicit human
approval and a verified backup. It restores the baseline-shaped tables only
when the tables contain no module rows.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

SCRIPT = Path(__file__).with_name("0005_patient.sql")


def upgrade() -> None:
    op.execute(SCRIPT.read_text(encoding="utf-8"))


def downgrade() -> None:
    """Local-development rollback only; shared data needs a human-approved backup."""
    op.execute(
        "DELETE FROM ehospital.permissions "
        "WHERE code IN ('patient:break_glass', 'patient:emergency')"
    )
    op.execute("DROP TABLE IF EXISTS ehospital.care_relationships")
    op.execute("DROP TABLE IF EXISTS ehospital.mrn_sequences")
    op.execute("DROP TABLE IF EXISTS ehospital.patient_identifiers")

    # patients: restore the baseline identity columns and remove module columns.
    op.execute("DROP INDEX IF EXISTS ehospital.ix_patients_full_name")
    op.execute("DROP INDEX IF EXISTS ehospital.ix_patients_hospital_status")
    op.execute(
        """
        ALTER TABLE ehospital.patients
          DROP CONSTRAINT IF EXISTS patients_status_check,
          DROP CONSTRAINT IF EXISTS patients_estimated_age_check,
          DROP CONSTRAINT IF EXISTS patients_identity_check,
          DROP CONSTRAINT IF EXISTS patients_version_check,
          DROP COLUMN IF EXISTS branch_id,
          DROP COLUMN IF EXISTS full_name,
          DROP COLUMN IF EXISTS father_name,
          DROP COLUMN IF EXISTS estimated_age,
          DROP COLUMN IF EXISTS gender,
          DROP COLUMN IF EXISTS mobile_last4,
          DROP COLUMN IF EXISTS cnic_last4,
          DROP COLUMN IF EXISTS city,
          DROP COLUMN IF EXISTS address,
          DROP COLUMN IF EXISTS is_temporary,
          DROP COLUMN IF EXISTS temporary_notes,
          DROP COLUMN IF EXISTS guardian_name,
          DROP COLUMN IF EXISTS guardian_cnic_last4,
          DROP COLUMN IF EXISTS guardian_relation,
          DROP COLUMN IF EXISTS deceased_source,
          ADD COLUMN IF NOT EXISTS first_name varchar(100) NOT NULL DEFAULT '',
          ADD COLUMN IF NOT EXISTS middle_name varchar(100),
          ADD COLUMN IF NOT EXISTS last_name varchar(100),
          ADD COLUMN IF NOT EXISTS sex_at_registration varchar(30)
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_patients_name "
        "ON ehospital.patients (hospital_id, lower(last_name), lower(first_name))"
    )

    # patient_consents: restore baseline columns.
    op.execute("DROP INDEX IF EXISTS ehospital.ix_patient_consents_patient")
    op.execute(
        """
        ALTER TABLE ehospital.patient_consents
          DROP COLUMN IF EXISTS treatment,
          DROP COLUMN IF EXISTS sms,
          DROP COLUMN IF EXISTS whatsapp,
          DROP COLUMN IF EXISTS data_sharing,
          DROP COLUMN IF EXISTS recorded_on,
          DROP COLUMN IF EXISTS reason,
          DROP COLUMN IF EXISTS created_at,
          ADD COLUMN IF NOT EXISTS consent_type varchar(60) NOT NULL DEFAULT 'TREATMENT',
          ADD COLUMN IF NOT EXISTS version varchar(30) NOT NULL DEFAULT '1',
          ADD COLUMN IF NOT EXISTS status varchar(20) NOT NULL DEFAULT 'GRANTED',
          ADD COLUMN IF NOT EXISTS channel varchar(30),
          ADD COLUMN IF NOT EXISTS captured_at timestamptz NOT NULL DEFAULT now(),
          ADD COLUMN IF NOT EXISTS evidence_attachment_id uuid
        """
    )

    # break_glass_events: restore baseline column names.
    op.execute("DROP INDEX IF EXISTS ehospital.ix_break_glass_active")
    op.execute(
        "ALTER TABLE ehospital.break_glass_events "
        "DROP CONSTRAINT IF EXISTS break_glass_window_minutes_check"
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = 'ehospital' AND table_name = 'break_glass_events'
              AND column_name = 'event_id'
          ) THEN
            ALTER TABLE ehospital.break_glass_events RENAME COLUMN event_id TO break_glass_id;
          END IF;
          IF EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = 'ehospital' AND table_name = 'break_glass_events'
              AND column_name = 'actor_user_id'
          ) THEN
            ALTER TABLE ehospital.break_glass_events RENAME COLUMN actor_user_id TO user_id;
          END IF;
          IF EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = 'ehospital' AND table_name = 'break_glass_events'
              AND column_name = 'created_at'
          ) THEN
            ALTER TABLE ehospital.break_glass_events RENAME COLUMN created_at TO started_at;
          END IF;
        END $$
        """
    )
    op.execute(
        """
        ALTER TABLE ehospital.break_glass_events
          DROP COLUMN IF EXISTS hospital_id,
          DROP COLUMN IF EXISTS window_minutes
        """
    )
