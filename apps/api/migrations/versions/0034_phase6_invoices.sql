-- Phase 6.2 Invoices.
CREATE TABLE IF NOT EXISTS ehospital.invoices (
    invoice_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
    patient_id uuid REFERENCES ehospital.patients ON DELETE SET NULL,
    invoice_type varchar(32) NOT NULL DEFAULT 'CONSOLIDATED' CHECK (invoice_type IN ('CONSOLIDATED','DEPARTMENT')),
    status varchar(32) NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','ISSUED','PAID','PARTIAL','VOID')),
    total_minor bigint NOT NULL DEFAULT 0,
    discount_minor bigint NOT NULL DEFAULT 0,
    tax_minor bigint NOT NULL DEFAULT 0,
    amount_paid_minor bigint NOT NULL DEFAULT 0,
    currency varchar(8) NOT NULL DEFAULT 'PKR',
    idempotency_key varchar(120),
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    created_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
    updated_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    deleted_by uuid REFERENCES ehospital.users ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS ehospital.invoice_items (
    invoice_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_id uuid NOT NULL REFERENCES ehospital.invoices ON DELETE CASCADE,
    charge_event_id uuid REFERENCES ehospital.charge_events ON DELETE SET NULL,
    description varchar(255) NOT NULL,
    quantity integer NOT NULL DEFAULT 1 CHECK (quantity > 0),
    unit_price_minor bigint NOT NULL DEFAULT 0,
    amount_minor bigint NOT NULL DEFAULT 0,
    tax_minor bigint NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_invoices_hospital_branch ON ehospital.invoices (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS idx_invoices_patient ON ehospital.invoices (patient_id);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON ehospital.invoices (status);
CREATE INDEX IF NOT EXISTS idx_invoice_items_invoice ON ehospital.invoice_items (invoice_id);
PYEOF