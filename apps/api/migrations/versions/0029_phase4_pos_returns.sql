-- Phase 4.4/4.5 pharmacy POS tagged interim receipts (ADR-007) and
-- sales returns to quarantine (PHAR-007, PHAR-008, PHAR-011).
-- No Billing invoice, payment, or cashier shift row is written here.

CREATE TABLE IF NOT EXISTS ehospital.pharmacy_sales (
  sale_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
  sale_no varchar(60) NOT NULL,
  patient_id uuid REFERENCES ehospital.patients ON DELETE RESTRICT,
  prescription_id uuid REFERENCES ehospital.prescriptions ON DELETE RESTRICT,
  interim_payment boolean NOT NULL DEFAULT true,
  interim_amount numeric(18,4) NOT NULL CHECK (interim_amount >= 0),
  payment_method varchar(40) NOT NULL DEFAULT 'CASH',
  idempotency_key varchar(120) NOT NULL UNIQUE,
  sold_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
  sold_at timestamptz NOT NULL DEFAULT now(),
  status varchar(20) NOT NULL DEFAULT 'COMPLETED',
  UNIQUE (hospital_id, branch_id, sale_no),
  CHECK (interim_payment = true),
  CHECK (status IN ('COMPLETED', 'RETURNED'))
);

CREATE TABLE IF NOT EXISTS ehospital.pharmacy_sale_items (
  sale_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  sale_id uuid NOT NULL REFERENCES ehospital.pharmacy_sales ON DELETE RESTRICT,
  medicine_id uuid NOT NULL REFERENCES ehospital.medicines ON DELETE RESTRICT,
  batch_id uuid NOT NULL REFERENCES ehospital.medicine_batches ON DELETE RESTRICT,
  quantity numeric(14,3) NOT NULL CHECK (quantity > 0),
  unit_price numeric(18,4) NOT NULL CHECK (unit_price >= 0),
  fefo_rank integer NOT NULL CHECK (fefo_rank >= 1)
);

CREATE TABLE IF NOT EXISTS ehospital.sales_returns (
  return_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
  sale_id uuid NOT NULL REFERENCES ehospital.pharmacy_sales ON DELETE RESTRICT,
  sale_item_id uuid NOT NULL REFERENCES ehospital.pharmacy_sale_items ON DELETE RESTRICT,
  quantity numeric(14,3) NOT NULL CHECK (quantity > 0),
  quarantine_batch_id uuid NOT NULL REFERENCES ehospital.medicine_batches ON DELETE RESTRICT,
  reason text NOT NULL,
  returned_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
  returned_at timestamptz NOT NULL DEFAULT now(),
  resolution varchar(20) NOT NULL DEFAULT 'PENDING',
  resolved_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  resolved_at timestamptz,
  resolution_reason text,
  stock_transaction_id uuid REFERENCES ehospital.stock_transactions ON DELETE RESTRICT,
  CHECK (resolution IN ('PENDING', 'RESTOCKED', 'WRITTEN_OFF'))
);

CREATE OR REPLACE FUNCTION ehospital.reject_sale_item_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'pharmacy_sale_items is append-only';
END; $$;
DROP TRIGGER IF EXISTS trg_pharmacy_sale_items_immutable ON ehospital.pharmacy_sale_items;
CREATE TRIGGER trg_pharmacy_sale_items_immutable
  BEFORE UPDATE OR DELETE ON ehospital.pharmacy_sale_items
  FOR EACH ROW EXECUTE FUNCTION ehospital.reject_sale_item_mutation();
