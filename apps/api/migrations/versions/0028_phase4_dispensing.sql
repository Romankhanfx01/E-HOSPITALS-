-- Phase 4.3 prescription verification and partial dispensing
-- (PHAR-003, PHAR-004, PHAR-006; PHAR-005 substitution disabled per TBD-10).
-- Evolves baseline dispensings/dispensing_items additively.

ALTER TABLE ehospital.dispensings
  ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS patient_id uuid REFERENCES ehospital.patients ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS verified_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS verified_at timestamptz,
  ADD COLUMN IF NOT EXISTS allergy_override_reason text,
  ADD COLUMN IF NOT EXISTS fefo_override_reason text;

UPDATE ehospital.dispensings d
SET hospital_id = p.hospital_id, patient_id = p.patient_id,
    verified_by = COALESCE(d.verified_by, d.dispensed_by),
    verified_at = COALESCE(d.verified_at, d.dispensed_at)
FROM ehospital.prescriptions p
WHERE d.prescription_id = p.prescription_id
  AND (d.hospital_id IS NULL OR d.patient_id IS NULL OR d.verified_by IS NULL);

ALTER TABLE ehospital.dispensings
  ALTER COLUMN hospital_id SET NOT NULL,
  ALTER COLUMN patient_id SET NOT NULL,
  ALTER COLUMN verified_by SET NOT NULL,
  ALTER COLUMN verified_at SET NOT NULL,
  DROP CONSTRAINT IF EXISTS dispensings_status_check,
  ADD CONSTRAINT dispensings_status_check CHECK (status IN ('PARTIAL', 'DISPENSED')),
  DROP CONSTRAINT IF EXISTS dispensings_allergy_override_check,
  ADD CONSTRAINT dispensings_allergy_override_check
    CHECK (allergy_override_reason IS NULL OR length(trim(allergy_override_reason)) > 0);

ALTER TABLE ehospital.dispensing_items
  ADD COLUMN IF NOT EXISTS medicine_id uuid REFERENCES ehospital.medicines ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS fefo_rank integer NOT NULL DEFAULT 1 CHECK (fefo_rank >= 1),
  ADD COLUMN IF NOT EXISTS substitution_enabled boolean NOT NULL DEFAULT false;

UPDATE ehospital.dispensing_items di
SET medicine_id = pi.medicine_id
FROM ehospital.prescription_items pi
WHERE di.prescription_item_id = pi.prescription_item_id AND di.medicine_id IS NULL;

ALTER TABLE ehospital.dispensing_items
  ALTER COLUMN medicine_id SET NOT NULL,
  DROP CONSTRAINT IF EXISTS dispensing_items_substitution_gate,
  ADD CONSTRAINT dispensing_items_substitution_gate CHECK (substitution_enabled = false);
CREATE INDEX IF NOT EXISTS ix_dispensing_items_prescription_item
  ON ehospital.dispensing_items(prescription_item_id);

CREATE OR REPLACE FUNCTION ehospital.reject_dispensing_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'dispensing records are append-only';
END; $$;
DROP TRIGGER IF EXISTS trg_dispensings_immutable ON ehospital.dispensings;
CREATE TRIGGER trg_dispensings_immutable
  BEFORE UPDATE OR DELETE ON ehospital.dispensings
  FOR EACH ROW EXECUTE FUNCTION ehospital.reject_dispensing_mutation();
DROP TRIGGER IF EXISTS trg_dispensing_items_immutable ON ehospital.dispensing_items;
CREATE TRIGGER trg_dispensing_items_immutable
  BEFORE UPDATE OR DELETE ON ehospital.dispensing_items
  FOR EACH ROW EXECUTE FUNCTION ehospital.reject_dispensing_mutation();
