-- Organization & Admin (Phase 1.4). Extends baseline master-data tables only;
-- no patient data is created. Downgrade is local-development only.

-- Hospital profile, versioned settings snapshot and settings history.
ALTER TABLE ehospital.hospitals
  ADD COLUMN IF NOT EXISTS address text,
  ADD COLUMN IF NOT EXISTS phone varchar(40),
  ADD COLUMN IF NOT EXISTS email varchar(254),
  ADD COLUMN IF NOT EXISTS website varchar(254),
  ADD COLUMN IF NOT EXISTS logo_url varchar(500),
  ADD COLUMN IF NOT EXISTS registration_no varchar(120),
  ADD COLUMN IF NOT EXISTS licence_no varchar(120),
  ADD COLUMN IF NOT EXISTS settings jsonb NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS settings_version integer NOT NULL DEFAULT 1;

ALTER TABLE ehospital.hospitals
  DROP CONSTRAINT IF EXISTS hospitals_settings_version_check;
ALTER TABLE ehospital.hospitals
  ADD CONSTRAINT hospitals_settings_version_check CHECK (settings_version >= 1);

CREATE TABLE IF NOT EXISTS ehospital.hospital_settings_history (
  history_id bigserial PRIMARY KEY,
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  version integer NOT NULL CHECK (version >= 1),
  settings jsonb NOT NULL,
  changed_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  changed_at timestamptz NOT NULL DEFAULT now(),
  reason text,
  UNIQUE (hospital_id, version)
);

-- Department configuration.
ALTER TABLE ehospital.departments
  ADD COLUMN IF NOT EXISTS head_user_id uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS opd_days jsonb NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS operating_hours jsonb NOT NULL DEFAULT '{}'::jsonb;

-- Staff profile and keyed CNIC lookup hash.
ALTER TABLE ehospital.staff
  ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS email varchar(254),
  ADD COLUMN IF NOT EXISTS designation varchar(120),
  ADD COLUMN IF NOT EXISTS joining_date date,
  ADD COLUMN IF NOT EXISTS cnic_encrypted bytea,
  ADD COLUMN IF NOT EXISTS cnic_search_hash bytea,
  ADD COLUMN IF NOT EXISTS cnic_last4 varchar(4);

CREATE INDEX IF NOT EXISTS ix_staff_cnic_hash
  ON ehospital.staff (hospital_id, cnic_search_hash);
CREATE INDEX IF NOT EXISTS ix_staff_department
  ON ehospital.staff (hospital_id, department_id);

-- Doctors become tenant-scoped with credential tracking.
ALTER TABLE ehospital.doctors
  ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS consultation_fee numeric(18,2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS credential_alert_days integer NOT NULL DEFAULT 30,
  ADD COLUMN IF NOT EXISTS status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

ALTER TABLE ehospital.doctors
  DROP CONSTRAINT IF EXISTS doctors_consultation_fee_check;
ALTER TABLE ehospital.doctors
  ADD CONSTRAINT doctors_consultation_fee_check CHECK (consultation_fee >= 0);
ALTER TABLE ehospital.doctors
  DROP CONSTRAINT IF EXISTS doctors_credential_alert_days_check;
ALTER TABLE ehospital.doctors
  ADD CONSTRAINT doctors_credential_alert_days_check
  CHECK (credential_alert_days BETWEEN 1 AND 365);
ALTER TABLE ehospital.doctors
  DROP CONSTRAINT IF EXISTS doctors_status_check;
ALTER TABLE ehospital.doctors
  ADD CONSTRAINT doctors_status_check CHECK (status IN ('ACTIVE','INACTIVE'));

CREATE INDEX IF NOT EXISTS ix_doctors_hospital ON ehospital.doctors (hospital_id);
CREATE INDEX IF NOT EXISTS ix_doctors_expiry ON ehospital.doctors (hospital_id, credential_expiry);

-- Doctor leave calendar (maintained in Phase 2.1 scheduling).
CREATE TABLE IF NOT EXISTS ehospital.doctor_leaves (
  leave_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  doctor_id uuid NOT NULL REFERENCES ehospital.doctors ON DELETE RESTRICT,
  leave_date date NOT NULL,
  reason varchar(200),
  created_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (doctor_id, leave_date)
);

-- Service catalogue.
ALTER TABLE ehospital.service_catalog
  ADD COLUMN IF NOT EXISTS description text,
  ADD COLUMN IF NOT EXISTS tax_applicable boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

-- Effective-dated tariffs: only one open-ended row per (service, branch, payer).
ALTER TABLE ehospital.service_prices
  ADD COLUMN IF NOT EXISTS change_reason text,
  ADD COLUMN IF NOT EXISTS created_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();

ALTER TABLE ehospital.service_prices
  DROP CONSTRAINT IF EXISTS service_prices_effective_window_check;
ALTER TABLE ehospital.service_prices
  ADD CONSTRAINT service_prices_effective_window_check
  CHECK (effective_to IS NULL OR effective_to > effective_from);

CREATE UNIQUE INDEX IF NOT EXISTS ux_service_prices_current
  ON ehospital.service_prices (service_id, branch_id, payer_code)
  WHERE effective_to IS NULL;
CREATE INDEX IF NOT EXISTS ix_service_prices_lookup
  ON ehospital.service_prices (service_id, branch_id, payer_code, effective_from DESC);

CREATE INDEX IF NOT EXISTS ix_departments_hospital
  ON ehospital.departments (hospital_id, branch_id);
