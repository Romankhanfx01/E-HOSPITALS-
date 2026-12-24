-- Phase 2.5 e-prescription safety vertical slice. Dispensing remains out of scope.
INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
 ('clinical:prescription_create','clinical','prescription_create','Create OPD prescription drafts'),
 ('clinical:prescription_finalize','clinical','prescription_finalize','Finalize OPD prescriptions after safety checks'),
 ('clinical:prescription_read','clinical','prescription_read','Read OPD prescriptions')
ON CONFLICT (code) DO NOTHING;

ALTER TABLE ehospital.medicines
  ADD COLUMN IF NOT EXISTS active_ingredient varchar(180);

CREATE TABLE IF NOT EXISTS ehospital.patient_allergies (
  allergy_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  patient_id uuid NOT NULL REFERENCES ehospital.patients ON DELETE RESTRICT,
  allergen varchar(180) NOT NULL,
  recorded_at timestamptz NOT NULL DEFAULT now(),
  recorded_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  UNIQUE (hospital_id, patient_id, allergen)
);
CREATE INDEX IF NOT EXISTS ix_patient_allergies_lookup ON ehospital.patient_allergies(hospital_id, patient_id);

ALTER TABLE ehospital.prescriptions
  ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS valid_from date,
  ADD COLUMN IF NOT EXISTS finalized_at timestamptz,
  ADD COLUMN IF NOT EXISTS finalized_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS safety_result jsonb,
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1;
UPDATE ehospital.prescriptions p SET hospital_id = pt.hospital_id, valid_from = COALESCE(valid_from, prescribed_at::date)
FROM ehospital.patients pt WHERE pt.patient_id = p.patient_id AND (p.hospital_id IS NULL OR p.valid_from IS NULL);
ALTER TABLE ehospital.prescriptions ALTER COLUMN hospital_id SET NOT NULL, ALTER COLUMN valid_from SET NOT NULL;
ALTER TABLE ehospital.prescriptions ADD CONSTRAINT prescriptions_validity_check CHECK (valid_until IS NULL OR valid_until >= valid_from);
CREATE INDEX IF NOT EXISTS ix_prescriptions_scope_patient ON ehospital.prescriptions(hospital_id, branch_id, patient_id, prescribed_at DESC);

ALTER TABLE ehospital.prescription_items ADD COLUMN IF NOT EXISTS active_ingredient varchar(180);

-- Finalized rows are append-only at the application boundary; this trigger also protects the DB.
CREATE OR REPLACE FUNCTION ehospital.reject_finalized_prescription_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status = 'FINALIZED' THEN RAISE EXCEPTION 'finalized prescription is immutable'; END IF;
  RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS trg_prescription_finalized_immutable ON ehospital.prescriptions;
CREATE TRIGGER trg_prescription_finalized_immutable BEFORE UPDATE ON ehospital.prescriptions
FOR EACH ROW EXECUTE FUNCTION ehospital.reject_finalized_prescription_update();
CREATE OR REPLACE FUNCTION ehospital.reject_finalized_item_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM ehospital.prescriptions p WHERE p.prescription_id = OLD.prescription_id AND p.status = 'FINALIZED') THEN RAISE EXCEPTION 'finalized prescription items are immutable'; END IF;
  RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS trg_prescription_item_finalized_immutable ON ehospital.prescription_items;
CREATE TRIGGER trg_prescription_item_finalized_immutable BEFORE UPDATE OR DELETE ON ehospital.prescription_items
FOR EACH ROW EXECUTE FUNCTION ehospital.reject_finalized_item_update();
