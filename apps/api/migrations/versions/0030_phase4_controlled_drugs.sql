-- Phase 4.6 controlled/narcotic drug register (PHAR-010).
-- Append-only; every movement has two distinct named signers, patient/prescription
-- reference when issued, running balance and discrepancy flag.

CREATE TABLE IF NOT EXISTS ehospital.controlled_drug_register (
  register_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
  medicine_id uuid NOT NULL REFERENCES ehospital.medicines ON DELETE RESTRICT,
  batch_id uuid REFERENCES ehospital.medicine_batches ON DELETE RESTRICT,
  movement_type varchar(20) NOT NULL,
  quantity_in numeric(14,3) NOT NULL DEFAULT 0 CHECK (quantity_in >= 0),
  quantity_out numeric(14,3) NOT NULL DEFAULT 0 CHECK (quantity_out >= 0),
  running_balance numeric(14,3) NOT NULL CHECK (running_balance >= 0),
  source_type varchar(50) NOT NULL,
  source_id uuid NOT NULL,
  patient_id uuid REFERENCES ehospital.patients ON DELETE RESTRICT,
  prescription_id uuid REFERENCES ehospital.prescriptions ON DELETE RESTRICT,
  signer_one_id uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
  signer_two_id uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
  discrepancy boolean NOT NULL DEFAULT false,
  discrepancy_note text,
  recorded_at timestamptz NOT NULL DEFAULT now(),
  CHECK (signer_one_id <> signer_two_id),
  CHECK ((quantity_in > 0 AND quantity_out = 0) OR (quantity_out > 0 AND quantity_in = 0)),
  CHECK (movement_type IN ('RECEIPT', 'ISSUE', 'ADJUSTMENT')),
  CHECK (discrepancy = false OR (discrepancy_note IS NOT NULL AND length(trim(discrepancy_note)) > 0))
);
CREATE INDEX IF NOT EXISTS ix_controlled_drug_register_medicine
  ON ehospital.controlled_drug_register(hospital_id, branch_id, medicine_id, recorded_at DESC);

CREATE OR REPLACE FUNCTION ehospital.reject_controlled_register_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'controlled_drug_register is append-only';
END; $$;
DROP TRIGGER IF EXISTS trg_controlled_drug_register_immutable ON ehospital.controlled_drug_register;
CREATE TRIGGER trg_controlled_drug_register_immutable
  BEFORE UPDATE OR DELETE ON ehospital.controlled_drug_register
  FOR EACH ROW EXECUTE FUNCTION ehospital.reject_controlled_register_mutation();
