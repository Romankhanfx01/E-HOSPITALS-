-- Phase 1 patient-search indexes.
--
-- The patient search accepts partial name, MRN, father-name and MRN-alias
-- input, so wildcard predicates need trigram GIN indexes. Mobile last4 is an
-- exact equality lookup and gets a btree index so PostgreSQL can combine the
-- OR branches without falling back to a full patient table scan at the
-- documented ten-year retention scale.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX IF NOT EXISTS ix_patients_full_name_trgm
  ON ehospital.patients USING gin (full_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS ix_patients_mrn_trgm
  ON ehospital.patients USING gin (mrn gin_trgm_ops);
CREATE INDEX IF NOT EXISTS ix_patients_father_name_trgm
  ON ehospital.patients USING gin (father_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS ix_patients_mobile_last4
  ON ehospital.patients (hospital_id, mobile_last4);
CREATE INDEX IF NOT EXISTS ix_patient_identifiers_mrn_trgm
  ON ehospital.patient_identifiers USING gin (mrn gin_trgm_ops);
