-- Phase 2 closure: complete permission catalogue, reconcile baseline tables with
-- the OPD application repositories, and bind idempotency keys to request payloads.
INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('reception:visit_manage', 'reception', 'visit_manage', 'Register and manage OPD visits'),
  ('reception:queue_manage', 'reception', 'queue_manage', 'Issue and transition OPD queue tokens'),
  ('reception:queue_read', 'reception', 'queue_read', 'View the OPD queue'),
  ('clinical:consultation_view', 'clinical', 'consultation_view', 'View OPD consultations'),
  ('clinical:consultation_manage', 'clinical', 'consultation_manage', 'Create and edit OPD consultations, vitals, and diagnoses'),
  ('clinical:consultation_finalize', 'clinical', 'consultation_finalize', 'Finalize OPD consultations'),
  ('clinical:consultation_addendum', 'clinical', 'consultation_addendum', 'Add attributed consultation addenda')
ON CONFLICT (code) DO NOTHING;

-- The baseline medicines table predates Phase 2. Reconcile it with the catalogue
-- repository without destroying any existing synthetic rows.
ALTER TABLE ehospital.medicines
  ADD COLUMN IF NOT EXISTS unit varchar(40) NOT NULL DEFAULT 'UNIT',
  ADD COLUMN IF NOT EXISTS active_ingredient varchar(180),
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1;

ALTER TABLE ehospital.medicines
  DROP CONSTRAINT IF EXISTS medicines_status_check,
  ADD CONSTRAINT medicines_status_check CHECK (status IN ('ACTIVE', 'INACTIVE')),
  DROP CONSTRAINT IF EXISTS medicines_version_check,
  ADD CONSTRAINT medicines_version_check CHECK (version > 0);

-- Prescription branch scoping became mandatory in Phase 2.5; backfill legacy
-- rows from their consultation before enforcing NOT NULL.
UPDATE ehospital.prescriptions p
SET branch_id = c.branch_id
FROM ehospital.consultations c
WHERE c.consultation_id = p.consultation_id AND p.branch_id IS NULL;
ALTER TABLE ehospital.prescriptions
  ALTER COLUMN branch_id SET NOT NULL,
  ALTER COLUMN status SET DEFAULT 'DRAFT';

ALTER TABLE ehospital.idempotency_keys
  ADD COLUMN IF NOT EXISTS request_hash varchar(64);
