-- Phase 2.1 OPD scheduling extensions. Existing baseline tables are extended safely.
INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
 ('reception:appointment_manage', 'reception', 'appointment_manage', 'Book and manage OPD appointments'),
 ('organization:schedule_manage', 'organization', 'schedule_manage', 'Create and maintain doctor schedules and leave'),
 ('organization:schedule_read', 'organization', 'schedule_read', 'Read doctor schedules and availability')
ON CONFLICT (code) DO NOTHING;

-- Existing doctor_schedules rows predate Phase 2.1. Preserve their recurrence model
-- and add the tenant, capacity, audit, and optimistic-locking fields.
ALTER TABLE ehospital.doctor_schedules
  ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS slot_duration_minutes integer,
  ADD COLUMN IF NOT EXISTS maximum_patients integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS active boolean NOT NULL DEFAULT true,
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS created_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_by uuid REFERENCES ehospital.users ON DELETE RESTRICT;
UPDATE ehospital.doctor_schedules s
SET hospital_id = d.hospital_id,
    slot_duration_minutes = COALESCE(s.slot_duration_minutes, s.slot_minutes)
FROM ehospital.doctors d
WHERE d.doctor_id = s.doctor_id
  AND (s.hospital_id IS NULL OR s.slot_duration_minutes IS NULL);
UPDATE ehospital.doctor_schedules
SET slot_duration_minutes = COALESCE(slot_duration_minutes, slot_minutes, 15)
WHERE slot_duration_minutes IS NULL;
ALTER TABLE ehospital.doctor_schedules
  ALTER COLUMN hospital_id SET NOT NULL,
  ALTER COLUMN slot_duration_minutes SET NOT NULL;
ALTER TABLE ehospital.doctor_schedules
  DROP CONSTRAINT IF EXISTS doctor_schedules_capacity_check,
  ADD CONSTRAINT doctor_schedules_capacity_check CHECK (maximum_patients > 0),
  DROP CONSTRAINT IF EXISTS doctor_schedules_duration_check,
  ADD CONSTRAINT doctor_schedules_duration_check CHECK (slot_duration_minutes > 0);
CREATE INDEX IF NOT EXISTS ix_doctor_schedules_lookup
  ON ehospital.doctor_schedules (hospital_id, branch_id, doctor_id, weekday, active);

-- Existing leave dates remain valid; expose them as half-open timezone-aware intervals.
ALTER TABLE ehospital.doctor_leaves
  ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS starts_at timestamptz,
  ADD COLUMN IF NOT EXISTS ends_at timestamptz,
  ADD COLUMN IF NOT EXISTS status varchar(20) NOT NULL DEFAULT 'APPROVED',
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1;
UPDATE ehospital.doctor_leaves l
SET hospital_id = d.hospital_id,
    branch_id = d.branch_id,
    starts_at = (l.leave_date::timestamp AT TIME ZONE 'Asia/Karachi'),
    ends_at = ((l.leave_date + 1)::timestamp AT TIME ZONE 'Asia/Karachi')
FROM ehospital.doctors d
WHERE d.doctor_id = l.doctor_id
  AND (l.hospital_id IS NULL OR l.branch_id IS NULL OR l.starts_at IS NULL OR l.ends_at IS NULL);
ALTER TABLE ehospital.doctor_leaves
  ALTER COLUMN hospital_id SET NOT NULL,
  ALTER COLUMN branch_id SET NOT NULL,
  ALTER COLUMN starts_at SET NOT NULL,
  ALTER COLUMN ends_at SET NOT NULL,
  DROP CONSTRAINT IF EXISTS doctor_leaves_interval_check,
  ADD CONSTRAINT doctor_leaves_interval_check CHECK (starts_at < ends_at),
  DROP CONSTRAINT IF EXISTS doctor_leaves_status_check,
  ADD CONSTRAINT doctor_leaves_status_check CHECK (status IN ('APPROVED', 'CANCELLED'));
CREATE INDEX IF NOT EXISTS ix_doctor_leaves_scope_interval
  ON ehospital.doctor_leaves (hospital_id, branch_id, doctor_id, starts_at, ends_at);

-- appointments exists in the starter schema and is referenced by patient_visits;
-- extend it rather than replacing it or dropping historical rows.
ALTER TABLE ehospital.appointments
  ADD COLUMN IF NOT EXISTS appointment_no varchar(40),
  ADD COLUMN IF NOT EXISTS scheduled_at timestamptz,
  ADD COLUMN IF NOT EXISTS source varchar(20) NOT NULL DEFAULT 'BOOKED',
  ADD COLUMN IF NOT EXISTS cancellation_reason varchar(300),
  ADD COLUMN IF NOT EXISTS no_show_reason varchar(300),
  ADD COLUMN IF NOT EXISTS overbooked boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS overbooking_reason varchar(300),
  ADD COLUMN IF NOT EXISTS affected_by_leave boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS updated_by uuid REFERENCES ehospital.users ON DELETE RESTRICT;
UPDATE ehospital.appointments
SET scheduled_at = COALESCE(scheduled_at, appointment_at),
    appointment_no = COALESCE(appointment_no, 'LEGACY-' || replace(appointment_id::text, '-', ''))
WHERE scheduled_at IS NULL OR appointment_no IS NULL;
ALTER TABLE ehospital.appointments
  ALTER COLUMN appointment_no SET NOT NULL,
  ALTER COLUMN scheduled_at SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_appointments_hospital_number
  ON ehospital.appointments (hospital_id, appointment_no);
ALTER TABLE ehospital.appointments
  DROP CONSTRAINT IF EXISTS appointments_source_check,
  ADD CONSTRAINT appointments_source_check CHECK (source IN ('BOOKED', 'WALK_IN', 'FOLLOW_UP')),
  DROP CONSTRAINT IF EXISTS appointments_status_check,
  ADD CONSTRAINT appointments_status_check CHECK (status IN ('BOOKED', 'SCHEDULED', 'CANCELLED', 'NO_SHOW')),
  DROP CONSTRAINT IF EXISTS appointments_cancel_reason_check,
  ADD CONSTRAINT appointments_cancel_reason_check CHECK (
    status <> 'CANCELLED' OR NULLIF(trim(cancellation_reason), '') IS NOT NULL
  ),
  DROP CONSTRAINT IF EXISTS appointments_no_show_reason_check,
  ADD CONSTRAINT appointments_no_show_reason_check CHECK (
    status <> 'NO_SHOW' OR NULLIF(trim(no_show_reason), '') IS NOT NULL
  ),
  DROP CONSTRAINT IF EXISTS appointments_overbook_reason_check,
  ADD CONSTRAINT appointments_overbook_reason_check CHECK (
    NOT overbooked OR NULLIF(trim(overbooking_reason), '') IS NOT NULL
  );
CREATE INDEX IF NOT EXISTS ix_appointments_scope_date
  ON ehospital.appointments (hospital_id, branch_id, scheduled_at, doctor_id, status);
CREATE INDEX IF NOT EXISTS ix_appointments_patient
  ON ehospital.appointments (hospital_id, branch_id, patient_id, scheduled_at DESC);
