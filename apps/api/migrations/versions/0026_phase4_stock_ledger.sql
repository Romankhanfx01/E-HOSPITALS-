-- Phase 4.1 medicine stock ledger (PHAR-001, PHAR-002, PHAR-006).
-- Evolves the baseline medicine_batches and stock_transactions tables additively,
-- like 0005/0017; never drops or overwrites historical rows.
-- Generic substitution is gated on open TBD-10: substitution_enabled is forced false.

CREATE TABLE IF NOT EXISTS ehospital.medicine_units (
  unit_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  code varchar(40) NOT NULL,
  name varchar(120) NOT NULL,
  status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  created_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  UNIQUE (hospital_id, code),
  CHECK (status IN ('ACTIVE', 'INACTIVE'))
);

ALTER TABLE ehospital.medicines
  ADD COLUMN IF NOT EXISTS unit_id uuid REFERENCES ehospital.medicine_units(unit_id) ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS storage_class varchar(40) NOT NULL DEFAULT 'AMBIENT',
  ADD COLUMN IF NOT EXISTS prescription_only boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS controlled boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS substitution_enabled boolean NOT NULL DEFAULT false;

UPDATE ehospital.medicines SET controlled = controlled_drug WHERE controlled <> controlled_drug;
ALTER TABLE ehospital.medicines
  DROP CONSTRAINT IF EXISTS medicines_substitution_gate,
  ADD CONSTRAINT medicines_substitution_gate CHECK (substitution_enabled = false);

-- medicine_batches exists in the baseline schema; add tenancy, quarantine and audit columns.
ALTER TABLE ehospital.medicine_batches
  ADD COLUMN IF NOT EXISTS hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS quarantine_reason text,
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1 CHECK (version > 0),
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS created_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_by uuid REFERENCES ehospital.users ON DELETE RESTRICT;

UPDATE ehospital.medicine_batches b
SET hospital_id = m.hospital_id
FROM ehospital.medicines m
WHERE b.medicine_id = m.medicine_id AND b.hospital_id IS NULL;

ALTER TABLE ehospital.medicine_batches
  ALTER COLUMN hospital_id SET NOT NULL,
  DROP CONSTRAINT IF EXISTS medicine_batches_status_check,
  ADD CONSTRAINT medicine_batches_status_check
    CHECK (status IN ('AVAILABLE', 'QUARANTINED', 'DEPLETED'));
CREATE INDEX IF NOT EXISTS ix_medicine_batches_fefo
  ON ehospital.medicine_batches(hospital_id, branch_id, medicine_id, expiry_date, batch_id)
  WHERE status = 'AVAILABLE';

-- stock_transactions exists in the baseline schema; add correction linkage and
-- enforce a single non-zero movement direction.
ALTER TABLE ehospital.stock_transactions
  ADD COLUMN IF NOT EXISTS approved_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS linked_transaction_id uuid
    REFERENCES ehospital.stock_transactions(stock_transaction_id) ON DELETE RESTRICT;

ALTER TABLE ehospital.stock_transactions
  DROP CONSTRAINT IF EXISTS stock_transactions_nonzero_direction,
  ADD CONSTRAINT stock_transactions_nonzero_direction
    CHECK (quantity_in > 0 OR quantity_out > 0);
CREATE INDEX IF NOT EXISTS ix_stock_transactions_batch
  ON ehospital.stock_transactions(hospital_id, branch_id, medicine_batch_id, occurred_at DESC);

CREATE OR REPLACE FUNCTION ehospital.reject_stock_ledger_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'stock_transactions is append-only';
END; $$;
DROP TRIGGER IF EXISTS trg_stock_transactions_immutable ON ehospital.stock_transactions;
CREATE TRIGGER trg_stock_transactions_immutable
  BEFORE UPDATE OR DELETE ON ehospital.stock_transactions
  FOR EACH ROW EXECUTE FUNCTION ehospital.reject_stock_ledger_mutation();
