-- Phase 2.3 consultation vertical slice. Baseline tables are evolved in place.
ALTER TABLE ehospital.consultations
  ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT;
UPDATE ehospital.consultations c SET hospital_id = v.hospital_id, branch_id = v.branch_id FROM ehospital.patient_visits v WHERE v.visit_id = c.visit_id AND (c.hospital_id IS NULL OR c.branch_id IS NULL);
ALTER TABLE ehospital.consultations ALTER COLUMN hospital_id SET NOT NULL, ALTER COLUMN branch_id SET NOT NULL;
ALTER TABLE ehospital.vital_signs ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT, ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT;
-- Legacy vital rows may have no consultation_id; their visit is still the
-- authoritative clinical scope, so fall back to patient_visits when needed.
UPDATE ehospital.vital_signs s
SET hospital_id = COALESCE(
      (SELECT c.hospital_id FROM ehospital.consultations c WHERE c.consultation_id = s.consultation_id),
      v.hospital_id
    ),
    branch_id = COALESCE(
      (SELECT c.branch_id FROM ehospital.consultations c WHERE c.consultation_id = s.consultation_id),
      v.branch_id
    )
FROM ehospital.patient_visits v
WHERE v.visit_id = s.visit_id AND (s.hospital_id IS NULL OR s.branch_id IS NULL);
ALTER TABLE ehospital.vital_signs ALTER COLUMN hospital_id SET NOT NULL, ALTER COLUMN branch_id SET NOT NULL;
ALTER TABLE ehospital.diagnoses ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT, ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT;
UPDATE ehospital.diagnoses d SET hospital_id = c.hospital_id, branch_id = c.branch_id FROM ehospital.consultations c WHERE c.consultation_id = d.consultation_id AND (d.hospital_id IS NULL OR d.branch_id IS NULL);
ALTER TABLE ehospital.diagnoses ALTER COLUMN hospital_id SET NOT NULL, ALTER COLUMN branch_id SET NOT NULL;
ALTER TABLE ehospital.consultation_addenda ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT, ADD COLUMN IF NOT EXISTS branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT;
UPDATE ehospital.consultation_addenda a SET hospital_id = c.hospital_id, branch_id = c.branch_id FROM ehospital.consultations c WHERE c.consultation_id = a.consultation_id AND (a.hospital_id IS NULL OR a.branch_id IS NULL);
ALTER TABLE ehospital.consultation_addenda ALTER COLUMN hospital_id SET NOT NULL, ALTER COLUMN branch_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_consultations_worklist ON ehospital.consultations(hospital_id, branch_id, doctor_id, status);
CREATE INDEX IF NOT EXISTS ix_consultation_vitals ON ehospital.vital_signs(consultation_id, measured_at);
CREATE INDEX IF NOT EXISTS ix_consultation_diagnoses ON ehospital.diagnoses(consultation_id);
CREATE OR REPLACE FUNCTION ehospital.prevent_final_consultation_mutation() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF OLD.status = 'FINAL' AND (NEW.note_text IS DISTINCT FROM OLD.note_text OR NEW.assessment IS DISTINCT FROM OLD.assessment OR NEW.plan IS DISTINCT FROM OLD.plan OR NEW.status IS DISTINCT FROM OLD.status) THEN RAISE EXCEPTION 'FINAL_CONSULTATION_IMMUTABLE'; END IF; RETURN NEW; END; $$;
DROP TRIGGER IF EXISTS consultations_final_immutable ON ehospital.consultations;
CREATE TRIGGER consultations_final_immutable BEFORE UPDATE ON ehospital.consultations FOR EACH ROW EXECUTE FUNCTION ehospital.prevent_final_consultation_mutation();
