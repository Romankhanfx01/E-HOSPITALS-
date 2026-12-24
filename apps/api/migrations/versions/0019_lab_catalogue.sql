-- Phase 3.1 laboratory catalogue (SRS §3.2.6, LAB-001).
-- No orders, samples, results, or reports in this slice.
INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('lab:catalogue_read', 'lab', 'catalogue_read', 'View laboratory tests, profiles, parameters, and reference ranges'),
  ('lab:catalogue_manage', 'lab', 'catalogue_manage', 'Manage laboratory catalogue entries and stage imports'),
  ('lab:catalogue_approve', 'lab', 'catalogue_approve', 'Department-head sign-off for staged laboratory catalogue imports')
ON CONFLICT (code) DO NOTHING;

-- Reconcile baseline lab tables with the catalogue domain (same pattern as 0017).
ALTER TABLE ehospital.lab_tests
  ADD COLUMN IF NOT EXISTS category varchar(60) NOT NULL DEFAULT 'BIOCHEMISTRY',
  ADD COLUMN IF NOT EXISTS loinc_code varchar(40),
  ADD COLUMN IF NOT EXISTS specimen_quantity varchar(80),
  ADD COLUMN IF NOT EXISTS container varchar(80),
  ADD COLUMN IF NOT EXISTS preparation_instructions text,
  ADD COLUMN IF NOT EXISTS expected_tat_minutes integer,
  ADD COLUMN IF NOT EXISTS service_id uuid REFERENCES ehospital.service_catalog ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1;

ALTER TABLE ehospital.lab_tests
  DROP CONSTRAINT IF EXISTS lab_tests_status_check,
  ADD CONSTRAINT lab_tests_status_check CHECK (status IN ('ACTIVE', 'INACTIVE')),
  DROP CONSTRAINT IF EXISTS lab_tests_category_check,
  ADD CONSTRAINT lab_tests_category_check CHECK (
    category IN ('HEMATOLOGY', 'BIOCHEMISTRY', 'MICROBIOLOGY', 'SEROLOGY',
                 'IMMUNOLOGY', 'CLINICAL_PATHOLOGY', 'OTHER')
  ),
  DROP CONSTRAINT IF EXISTS lab_tests_version_check,
  ADD CONSTRAINT lab_tests_version_check CHECK (version > 0),
  DROP CONSTRAINT IF EXISTS lab_tests_tat_check,
  ADD CONSTRAINT lab_tests_tat_check CHECK (expected_tat_minutes IS NULL OR expected_tat_minutes > 0),
  DROP CONSTRAINT IF EXISTS lab_tests_loinc_check,
  ADD CONSTRAINT lab_tests_loinc_check CHECK (loinc_code IS NULL OR loinc_code ~ '^[0-9]{5}-[0-9]$');

ALTER TABLE ehospital.lab_tests
  ADD CONSTRAINT uq_lab_tests_hospital_id UNIQUE (hospital_id, lab_test_id);

ALTER TABLE ehospital.lab_parameters
  ADD COLUMN IF NOT EXISTS decimal_precision smallint,
  ADD COLUMN IF NOT EXISTS status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

ALTER TABLE ehospital.lab_parameters
  DROP CONSTRAINT IF EXISTS lab_parameters_data_type_check,
  ADD CONSTRAINT lab_parameters_data_type_check CHECK (data_type IN ('NUMERIC', 'QUALITATIVE', 'TEXT')),
  DROP CONSTRAINT IF EXISTS lab_parameters_status_check,
  ADD CONSTRAINT lab_parameters_status_check CHECK (status IN ('ACTIVE', 'INACTIVE')),
  DROP CONSTRAINT IF EXISTS lab_parameters_version_check,
  ADD CONSTRAINT lab_parameters_version_check CHECK (version > 0),
  DROP CONSTRAINT IF EXISTS lab_parameters_decimal_precision_check,
  ADD CONSTRAINT lab_parameters_decimal_precision_check
    CHECK (decimal_precision IS NULL OR (decimal_precision >= 0 AND decimal_precision <= 10));

ALTER TABLE ehospital.reference_ranges
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

ALTER TABLE ehospital.reference_ranges
  DROP CONSTRAINT IF EXISTS reference_ranges_version_check,
  ADD CONSTRAINT reference_ranges_version_check CHECK (version > 0),
  DROP CONSTRAINT IF EXISTS reference_ranges_sex_check,
  ADD CONSTRAINT reference_ranges_sex_check CHECK (sex IS NULL OR sex IN ('M', 'F', 'ANY')),
  DROP CONSTRAINT IF EXISTS reference_ranges_bounds_check,
  ADD CONSTRAINT reference_ranges_bounds_check CHECK (low_value IS NULL OR high_value IS NULL OR high_value >= low_value),  -- noqa: E501
  DROP CONSTRAINT IF EXISTS reference_ranges_critical_bounds_check,
  ADD CONSTRAINT reference_ranges_critical_bounds_check CHECK (critical_low IS NULL OR critical_high IS NULL OR critical_high >= critical_low),  -- noqa: E501
  DROP CONSTRAINT IF EXISTS reference_ranges_effective_check,
  ADD CONSTRAINT reference_ranges_effective_check CHECK (effective_to IS NULL OR effective_to >= effective_from);

-- At most one currently effective range per parameter, age band and sex.
-- Closing the prior band via effective_to preserves version history for reports.
CREATE UNIQUE INDEX IF NOT EXISTS uq_reference_ranges_active_band
  ON ehospital.reference_ranges (
    parameter_id,
    COALESCE(age_min_days, -1),
    COALESCE(age_max_days, -1),
    COALESCE(sex, 'ANY')
  )
  WHERE effective_to IS NULL;

CREATE TABLE IF NOT EXISTS ehospital.lab_profiles (
  lab_profile_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  code varchar(60) NOT NULL,
  name varchar(180) NOT NULL,
  category varchar(60) NOT NULL DEFAULT 'PANEL',
  department_id uuid REFERENCES ehospital.departments ON DELETE RESTRICT,
  loinc_code varchar(40),
  specimen_type varchar(80),
  service_id uuid REFERENCES ehospital.service_catalog ON DELETE RESTRICT,
  status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (hospital_id, code),
  UNIQUE (hospital_id, lab_profile_id),
  CHECK (status IN ('ACTIVE', 'INACTIVE')),
  CHECK (version > 0),
  CHECK (category IN ('HEMATOLOGY', 'BIOCHEMISTRY', 'MICROBIOLOGY', 'SEROLOGY',
                      'IMMUNOLOGY', 'CLINICAL_PATHOLOGY', 'PANEL', 'OTHER')),
  CHECK (loinc_code IS NULL OR loinc_code ~ '^[0-9]{5}-[0-9]$')
);

CREATE TABLE IF NOT EXISTS ehospital.lab_profile_items (
  lab_profile_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  lab_profile_id uuid NOT NULL,
  lab_test_id uuid NOT NULL,
  position integer NOT NULL DEFAULT 0 CHECK (position >= 0),
  FOREIGN KEY (hospital_id, lab_profile_id)
    REFERENCES ehospital.lab_profiles (hospital_id, lab_profile_id) ON DELETE RESTRICT,
  FOREIGN KEY (hospital_id, lab_test_id)
    REFERENCES ehospital.lab_tests (hospital_id, lab_test_id) ON DELETE RESTRICT,
  UNIQUE (lab_profile_id, lab_test_id)
);

-- Staged import requires department-head sign-off by a different user.
CREATE TABLE IF NOT EXISTS ehospital.lab_catalogue_imports (
  import_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  department_id uuid NOT NULL REFERENCES ehospital.departments ON DELETE RESTRICT,
  source_label varchar(160) NOT NULL,
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'array'),
  status varchar(20) NOT NULL DEFAULT 'STAGED',
  staged_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
  staged_at timestamptz NOT NULL DEFAULT now(),
  approved_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  approved_at timestamptz,
  approval_note text,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (status IN ('STAGED', 'APPROVED', 'REJECTED')),
  CHECK (version > 0),
  CHECK (status <> 'APPROVED' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)),
  CHECK (status <> 'APPROVED' OR approved_by <> staged_by)
);

CREATE INDEX IF NOT EXISTS ix_lab_tests_scope
  ON ehospital.lab_tests (hospital_id, status, category, code);
CREATE INDEX IF NOT EXISTS ix_lab_parameters_test
  ON ehospital.lab_parameters (lab_test_id, code);
CREATE INDEX IF NOT EXISTS ix_reference_ranges_lookup
  ON ehospital.reference_ranges (parameter_id, effective_from DESC, effective_to DESC NULLS FIRST);
CREATE INDEX IF NOT EXISTS ix_lab_profiles_scope
  ON ehospital.lab_profiles (hospital_id, status, code);
CREATE INDEX IF NOT EXISTS ix_lab_catalogue_imports_scope
  ON ehospital.lab_catalogue_imports (hospital_id, department_id, status, staged_at DESC);
