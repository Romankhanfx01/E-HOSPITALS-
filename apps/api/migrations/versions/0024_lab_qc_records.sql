-- Phase 3.6 laboratory quality control (SRS §3.2.6, LAB-010).
-- Daily QC entry per analyzer/test/control lot; out-of-range QC blocks result
-- verification for affected tests until resolved or manager override with reason.

INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('lab:qc_read', 'lab_qc_record', 'read', 'Read laboratory quality-control records'),
  ('lab:qc_manage', 'lab_qc_record', 'manage', 'Record daily laboratory quality-control runs'),
  ('lab:qc_resolve', 'lab_qc_record', 'resolve', 'Resolve out-of-range laboratory quality-control runs'),
  ('lab:qc_override', 'lab_qc_record', 'override', 'Manager override of out-of-range laboratory quality control with reason')
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS ehospital.lab_qc_records (
  qc_record_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_test_id uuid NOT NULL REFERENCES ehospital.lab_tests ON DELETE RESTRICT,
  hospital_id uuid NOT NULL,
  branch_id uuid NOT NULL,
  analyzer_code varchar(64) NOT NULL,
  control_lot varchar(64) NOT NULL,
  qc_date date NOT NULL,
  expected_value numeric(18,6) NOT NULL,
  accepted_min numeric(18,6) NOT NULL,
  accepted_max numeric(18,6) NOT NULL,
  observed_value numeric(18,6) NOT NULL,
  status varchar(20) NOT NULL DEFAULT 'IN_RANGE',
  resolution_note text,
  resolved_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  resolved_at timestamptz,
  override_reason text,
  overridden_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  overridden_at timestamptz,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT lab_qc_records_status_check CHECK (
    status IN ('IN_RANGE', 'OUT_OF_RANGE', 'RESOLVED', 'OVERRIDDEN')
  ),
  CONSTRAINT lab_qc_records_accepted_range_check CHECK (accepted_min <= accepted_max),
  CONSTRAINT lab_qc_records_version_check CHECK (version > 0),
  CONSTRAINT lab_qc_records_resolution_check CHECK (
    (status = 'RESOLVED' AND resolution_note IS NOT NULL AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL)
    OR (status <> 'RESOLVED' AND (resolution_note IS NULL OR resolved_by IS NULL OR resolved_at IS NULL))
  ),
  CONSTRAINT lab_qc_records_override_check CHECK (
    (status = 'OVERRIDDEN' AND override_reason IS NOT NULL AND overridden_by IS NOT NULL AND overridden_at IS NOT NULL)
    OR (status <> 'OVERRIDDEN' AND (override_reason IS NULL OR overridden_by IS NULL OR overridden_at IS NULL))
  ),
  CONSTRAINT uq_lab_qc_records_daily_run UNIQUE (
    hospital_id, branch_id, lab_test_id, analyzer_code, control_lot, qc_date
  )
);

CREATE INDEX IF NOT EXISTS ix_lab_qc_records_hospital_branch_date
  ON ehospital.lab_qc_records (hospital_id, branch_id, qc_date DESC);
CREATE INDEX IF NOT EXISTS ix_lab_qc_records_test_status
  ON ehospital.lab_qc_records (lab_test_id, status);
CREATE INDEX IF NOT EXISTS ix_lab_qc_records_blocking
  ON ehospital.lab_qc_records (hospital_id, branch_id, lab_test_id, status);
