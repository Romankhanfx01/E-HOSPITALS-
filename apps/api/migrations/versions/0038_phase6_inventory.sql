-- Phase 6.6 inventory / procurement.
-- goods_receipts is the Phase 6 GRN model (ADR-006): separate from Phase 4 pharmacy_purchases.
-- Append-only: no hard deletes; statuses DRAFT/RECEIVED/POSTED/VOID with optimistic locking.

CREATE TABLE IF NOT EXISTS ehospital.suppliers (
    supplier_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
    supplier_code varchar(60) NOT NULL,
    name varchar(255) NOT NULL,
    contact_person varchar(255),
    phone varchar(40),
    email varchar(255),
    address text,
    status varchar(20) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','INACTIVE')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    deleted_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
    UNIQUE (hospital_id, supplier_code)
);

CREATE TABLE IF NOT EXISTS ehospital.goods_receipts (
    receipt_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
    receipt_no varchar(60) NOT NULL,
    supplier_id uuid REFERENCES ehospital.suppliers ON DELETE RESTRICT,
    supplier_name varchar(255) NOT NULL,
    purchase_order_no varchar(60),
    status varchar(32) NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','RECEIVED','POSTED','VOID')),
    currency varchar(8) NOT NULL DEFAULT 'PKR',
    total_amount_minor bigint NOT NULL DEFAULT 0 CHECK (total_amount_minor >= 0),
    received_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
    received_at timestamptz,
    posted_at timestamptz,
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    deleted_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
    UNIQUE (hospital_id, branch_id, receipt_no)
);

CREATE TABLE IF NOT EXISTS ehospital.goods_receipt_items (
    item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    receipt_id uuid NOT NULL REFERENCES ehospital.goods_receipts ON DELETE CASCADE,
    medicine_id uuid NOT NULL REFERENCES ehospital.medicines ON DELETE RESTRICT,
    batch_id uuid REFERENCES ehospital.medicine_batches ON DELETE RESTRICT,
    batch_no varchar(100) NOT NULL,
    expiry_date date NOT NULL,
    quantity numeric(14,3) NOT NULL CHECK (quantity > 0),
    unit_cost_minor bigint NOT NULL CHECK (unit_cost_minor >= 0),
    line_amount_minor bigint NOT NULL CHECK (line_amount_minor >= 0),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_suppliers_hospital_branch ON ehospital.suppliers (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS idx_suppliers_status ON ehospital.suppliers (status);
CREATE INDEX IF NOT EXISTS idx_goods_receipts_hospital_branch ON ehospital.goods_receipts (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS idx_goods_receipts_status ON ehospital.goods_receipts (status);
CREATE INDEX IF NOT EXISTS idx_goods_receipts_supplier ON ehospital.goods_receipts (supplier_id);
CREATE INDEX IF NOT EXISTS idx_goods_receipt_items_receipt ON ehospital.goods_receipt_items (receipt_id);
CREATE INDEX IF NOT EXISTS idx_goods_receipt_items_medicine ON ehospital.goods_receipt_items (medicine_id);

INSERT INTO ehospital.permissions (code, resource, action, description) VALUES
 ('inventory:read','inventory','read','View inventory and procurement records') ON CONFLICT (code) DO NOTHING;
INSERT INTO ehospital.permissions (code, resource, action, description) VALUES
 ('inventory:manage','inventory','manage','Create, post, and void inventory receipts') ON CONFLICT (code) DO NOTHING;
