-- Patient & Reception (sub-phase 1.6). Synthetic schema only: no patient data.
-- All business keys are tenant-scoped; MRN check digit follows TBD-06 (see module README).
--
-- The starter baseline already creates patients, patient_consents,
-- break_glass_events and patient_merges with a different column layout. This
-- migration EVOLVES those baseline tables (add/backfill/rename) so the module
-- repositories work against PostgreSQL; it never relies on CREATE TABLE IF NOT
-- EXISTS silently keeping the old shape.

-- ---------------------------------------------------------------------------
-- 1. patients: transform the baseline identity row into the module schema.
-- ---------------------------------------------------------------------------
ALTER TABLE ehospital.patients
  ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS full_name varchar(180),
  ADD COLUMN IF NOT EXISTS father_name varchar(180),
  ADD COLUMN IF NOT EXISTS estimated_age integer,
  ADD COLUMN IF NOT EXISTS gender varchar(10),
  ADD COLUMN IF NOT EXISTS mobile_last4 varchar(4),
  ADD COLUMN IF NOT EXISTS cnic_last4 varchar(4),
  ADD COLUMN IF NOT EXISTS city varchar(120),
  ADD COLUMN IF NOT EXISTS address varchar(500),
  ADD COLUMN IF NOT EXISTS is_temporary boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS temporary_notes text,
  ADD COLUMN IF NOT EXISTS guardian_name varchar(180),
  ADD COLUMN IF NOT EXISTS guardian_cnic_last4 varchar(4),
  ADD COLUMN IF NOT EXISTS guardian_relation varchar(60),
  ADD COLUMN IF NOT EXISTS deceased_at timestamptz,
  ADD COLUMN IF NOT EXISTS deceased_source varchar(160);

-- Backfill from the baseline name/sex columns (safe on an empty database and
-- preserves any representative rows present before this migration runs).
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'ehospital' AND table_name = 'patients'
      AND column_name = 'first_name'
  ) THEN
    EXECUTE $backfill$
      UPDATE ehospital.patients
      SET full_name = COALESCE(
            NULLIF(trim(full_name), ''),
            NULLIF(trim(concat_ws(' ', first_name, middle_name, last_name)), ''),
            'Unknown patient'
          ),
          gender = COALESCE(
            NULLIF(trim(gender), ''),
            NULLIF(trim(sex_at_registration), ''),
            'U'
          )
      WHERE full_name IS NULL OR gender IS NULL
    $backfill$;
  END IF;
END $$;

UPDATE ehospital.patients
SET full_name = COALESCE(NULLIF(trim(full_name), ''), 'Unknown patient'),
    gender = COALESCE(NULLIF(trim(gender), ''), 'U')
WHERE full_name IS NULL OR gender IS NULL;

-- Resolve a branch for any pre-existing row from the same hospital; new rows
-- always carry the branch chosen by the registration actor.
UPDATE ehospital.patients p
SET branch_id = b.branch_id
FROM (
  SELECT DISTINCT ON (hospital_id) hospital_id, branch_id
  FROM ehospital.branches
  ORDER BY hospital_id, branch_id
) b
WHERE p.hospital_id = b.hospital_id AND p.branch_id IS NULL;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM ehospital.patients WHERE branch_id IS NULL) THEN
    RAISE EXCEPTION
      'patients rows exist without a branch; create a branch before applying 0005';
  END IF;
END $$;

ALTER TABLE ehospital.patients
  ALTER COLUMN branch_id SET NOT NULL,
  ALTER COLUMN full_name SET NOT NULL,
  ALTER COLUMN gender SET NOT NULL;

-- Legacy name columns are superseded by full_name/father_name/gender.
DROP INDEX IF EXISTS ehospital.ix_patients_name;
ALTER TABLE ehospital.patients
  DROP COLUMN IF EXISTS first_name,
  DROP COLUMN IF EXISTS middle_name,
  DROP COLUMN IF EXISTS last_name,
  DROP COLUMN IF EXISTS sex_at_registration;

ALTER TABLE ehospital.patients
  DROP CONSTRAINT IF EXISTS patients_status_check,
  ADD CONSTRAINT patients_status_check
    CHECK (status IN ('ACTIVE','TEMPORARY','MERGED','DEACTIVATED','DECEASED')),
  DROP CONSTRAINT IF EXISTS patients_estimated_age_check,
  ADD CONSTRAINT patients_estimated_age_check
    CHECK (estimated_age IS NULL OR (estimated_age >= 0 AND estimated_age <= 120)),
  DROP CONSTRAINT IF EXISTS patients_identity_check,
  ADD CONSTRAINT patients_identity_check
    CHECK (date_of_birth IS NOT NULL OR (estimated_age IS NOT NULL AND is_temporary)),
  DROP CONSTRAINT IF EXISTS patients_version_check,
  ADD CONSTRAINT patients_version_check CHECK (version >= 1);

CREATE INDEX IF NOT EXISTS ix_patients_hospital_status
  ON ehospital.patients (hospital_id, status);
CREATE INDEX IF NOT EXISTS ix_patients_cnic_hash
  ON ehospital.patients (hospital_id, cnic_search_hash);
CREATE INDEX IF NOT EXISTS ix_patients_full_name
  ON ehospital.patients (hospital_id, full_name);

-- ---------------------------------------------------------------------------
-- 2. MRN aliases and per-hospital sequences (new tables).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ehospital.patient_identifiers (
  identifier_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  patient_id uuid NOT NULL REFERENCES ehospital.patients ON DELETE RESTRICT,
  mrn varchar(60) NOT NULL UNIQUE,
  reason varchar(200),
  created_at timestamptz DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ehospital.mrn_sequences (
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  year integer NOT NULL,
  last_sequence integer NOT NULL DEFAULT 0,
  PRIMARY KEY (hospital_id, year),
  CONSTRAINT mrn_sequences_year_check CHECK (year BETWEEN 1000 AND 9999),
  CONSTRAINT mrn_sequences_last_check CHECK (last_sequence >= 0)
);

-- ---------------------------------------------------------------------------
-- 3. patient_consents: replace baseline consent_type/status rows with the
--    treatment/SMS/WhatsApp/data-sharing flag model.
-- ---------------------------------------------------------------------------
ALTER TABLE ehospital.patient_consents
  ADD COLUMN IF NOT EXISTS treatment boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS sms boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS whatsapp boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS data_sharing boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS recorded_on date,
  ADD COLUMN IF NOT EXISTS reason text,
  ADD COLUMN IF NOT EXISTS created_at timestamptz DEFAULT now();

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'ehospital' AND table_name = 'patient_consents'
      AND column_name = 'captured_at'
  ) THEN
    EXECUTE 'UPDATE ehospital.patient_consents '
            'SET recorded_on = (captured_at AT TIME ZONE ''Asia/Karachi'')::date '
            'WHERE recorded_on IS NULL';
  END IF;
END $$;

UPDATE ehospital.patient_consents
SET recorded_on = COALESCE(
  recorded_on,
  (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Karachi')::date
)
WHERE recorded_on IS NULL;

ALTER TABLE ehospital.patient_consents
  ALTER COLUMN recorded_on SET NOT NULL,
  DROP COLUMN IF EXISTS consent_type,
  DROP COLUMN IF EXISTS version,
  DROP COLUMN IF EXISTS status,
  DROP COLUMN IF EXISTS channel,
  DROP COLUMN IF EXISTS captured_at,
  DROP COLUMN IF EXISTS evidence_attachment_id;

CREATE INDEX IF NOT EXISTS ix_patient_consents_patient
  ON ehospital.patient_consents (patient_id, recorded_on DESC);

-- ---------------------------------------------------------------------------
-- 4. care_relationships (new): doctor-to-patient scope links.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ehospital.care_relationships (
  relationship_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  patient_id uuid NOT NULL REFERENCES ehospital.patients ON DELETE RESTRICT,
  doctor_user_id uuid NOT NULL,
  relationship_type varchar(30) NOT NULL DEFAULT 'ASSIGNED',
  created_at timestamptz DEFAULT now(),
  UNIQUE (patient_id, doctor_user_id)
);

CREATE INDEX IF NOT EXISTS ix_care_relationships_doctor
  ON ehospital.care_relationships (doctor_user_id, hospital_id);

-- ---------------------------------------------------------------------------
-- 5. break_glass_events: evolve baseline columns into the module shape while
--    keeping the review columns for AUD-004 reporting.
-- ---------------------------------------------------------------------------
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'ehospital' AND table_name = 'break_glass_events'
      AND column_name = 'break_glass_id'
  ) THEN
    ALTER TABLE ehospital.break_glass_events RENAME COLUMN break_glass_id TO event_id;
  END IF;
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'ehospital' AND table_name = 'break_glass_events'
      AND column_name = 'user_id'
  ) THEN
    ALTER TABLE ehospital.break_glass_events RENAME COLUMN user_id TO actor_user_id;
  END IF;
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'ehospital' AND table_name = 'break_glass_events'
      AND column_name = 'started_at'
  ) THEN
    ALTER TABLE ehospital.break_glass_events RENAME COLUMN started_at TO created_at;
  END IF;
END $$;

ALTER TABLE ehospital.break_glass_events
  ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS window_minutes integer;

UPDATE ehospital.break_glass_events e
SET hospital_id = p.hospital_id
FROM ehospital.patients p
WHERE e.patient_id = p.patient_id AND e.hospital_id IS NULL;

UPDATE ehospital.break_glass_events
SET window_minutes = GREATEST(
      1,
      LEAST(60, COALESCE(CEIL(EXTRACT(EPOCH FROM (expires_at - created_at)) / 60)::int, 30))
    )
WHERE window_minutes IS NULL;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM ehospital.break_glass_events WHERE hospital_id IS NULL) THEN
    RAISE EXCEPTION 'break_glass_events rows exist without a resolvable hospital_id';
  END IF;
END $$;

ALTER TABLE ehospital.break_glass_events
  ALTER COLUMN hospital_id SET NOT NULL,
  ALTER COLUMN window_minutes SET NOT NULL,
  DROP CONSTRAINT IF EXISTS break_glass_window_minutes_check,
  ADD CONSTRAINT break_glass_window_minutes_check
    CHECK (window_minutes BETWEEN 1 AND 60);

CREATE INDEX IF NOT EXISTS ix_break_glass_active
  ON ehospital.break_glass_events (patient_id, actor_user_id, expires_at);

-- ---------------------------------------------------------------------------
-- 6. patient_merges: baseline layout (source_patient_id = merged record,
--    target_patient_id = survivor, merged_by, merged_at) is kept as the merge
--    ledger; the repository writes these columns.
-- ---------------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- 7. Global permission catalogue additions.
-- ---------------------------------------------------------------------------
INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('patient:break_glass', 'patient', 'break_glass', 'Time-limited reasoned emergency access'),
  ('patient:emergency', 'patient', 'emergency', 'Register a temporary emergency patient')
ON CONFLICT (code) DO NOTHING;
