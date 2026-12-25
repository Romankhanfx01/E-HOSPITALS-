-- Phase 6.3 Payments & Advances.
CREATE TABLE IF NOT EXISTS ehospital.payments (
    payment_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
    invoice_id uuid REFERENCES ehospital.invoices ON DELETE SET NULL,
    patient_id uuid REFERENCES ehospital.patients ON DELETE SET NULL,
    amount_minor bigint NOT NULL CHECK (amount_minor > 0),
    payment_method varchar(32) NOT NULL CHECK (payment_method IN ('CASH','CARD','BANK_TRANSFER','ADVANCE','REFUND')),
    payment_type varchar(32) NOT NULL DEFAULT 'PAYMENT' CHECK (payment_type IN ('PAYMENT','ADVANCE','REFUND')),
    status varchar(32) NOT NULL DEFAULT 'COMPLETED' CHECK (status IN ('PENDING','COMPLETED','FAILED','REFUNDED')),
    reference_no varchar(120),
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

CREATE TABLE IF NOT EXISTS ehospital.advances (
    advance_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
    patient_id uuid NOT NULL REFERENCES ehospital.patients ON DELETE RESTRICT,
    amount_minor bigint NOT NULL CHECK (amount_minor > 0),
    balance_minor bigint NOT NULL DEFAULT 0,
    status varchar(32) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','CONSUMED','REFUNDED')),
    currency varchar(8) NOT NULL DEFAULT 'PKR',
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    created_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
    updated_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    deleted_by uuid REFERENCES ehospital.users ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_payments_hospital_branch ON ehospital.payments (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS idx_payments_invoice ON ehospital.payments (invoice_id);
CREATE INDEX IF NOT EXISTS idx_payments_patient ON ehospital.payments (patient_id);
CREATE INDEX IF NOT EXISTS idx_advances_patient ON ehospital.advances (patient_id);