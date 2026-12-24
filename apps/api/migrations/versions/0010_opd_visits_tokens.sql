-- Phase 2.2 OPD visits and queue tokens.
-- These tables are present in the baseline schema; evolve them in place so
-- existing visit/token data is preserved.
ALTER TABLE ehospital.patient_visits
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();
CREATE UNIQUE INDEX IF NOT EXISTS ux_patient_visits_scope_no
  ON ehospital.patient_visits (hospital_id, branch_id, visit_no);
CREATE INDEX IF NOT EXISTS ix_patient_visits_scope_date
  ON ehospital.patient_visits (hospital_id, branch_id, checked_in_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS ux_patient_visits_scope_id
  ON ehospital.patient_visits (hospital_id, branch_id, visit_id);

ALTER TABLE ehospital.opd_tokens
  ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();
UPDATE ehospital.opd_tokens t
SET hospital_id = v.hospital_id, branch_id = v.branch_id
FROM ehospital.patient_visits v
WHERE v.visit_id = t.visit_id AND (t.hospital_id IS NULL OR t.branch_id IS NULL);
ALTER TABLE ehospital.opd_tokens
  ALTER COLUMN hospital_id SET NOT NULL,
  ALTER COLUMN branch_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_opd_tokens_queue
  ON ehospital.opd_tokens (hospital_id, branch_id, department_id, status, issued_at);
