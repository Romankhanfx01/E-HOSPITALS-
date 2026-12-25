-- Phase 4.2 pharmacy purchases (interim GRN source per ADR-006),
-- expiry/quarantine alerts and configuration (PHAR-009, PHAR-012).

CREATE TABLE IF NOT EXISTS ehospital.pharmacy_purchases (
  purchase_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
  purchase_no varchar(60) NOT NULL,
  supplier_name varchar(180) NOT NULL,
  status varchar(20) NOT NULL DEFAULT 'RECEIVED',
  received_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
  received_at timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (hospital_id, branch_id, purchase_no),
  CHECK (status IN ('RECEIVED'))
);

CREATE TABLE IF NOT EXISTS ehospital.pharmacy_purchase_items (
  purchase_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  purchase_id uuid NOT NULL REFERENCES ehospital.pharmacy_purchases ON DELETE RESTRICT,
  medicine_id uuid NOT NULL REFERENCES ehospital.medicines ON DELETE RESTRICT,
  batch_id uuid NOT NULL REFERENCES ehospital.medicine_batches ON DELETE RESTRICT,
  batch_no varchar(100) NOT NULL,
  expiry_date date NOT NULL,
  quantity numeric(14,3) NOT NULL CHECK (quantity > 0),
  unit_cost numeric(18,4) NOT NULL CHECK (unit_cost >= 0)
);

CREATE TABLE IF NOT EXISTS ehospital.pharmacy_alert_config (
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
  low_stock_threshold numeric(14,3) NOT NULL DEFAULT 10 CHECK (low_stock_threshold >= 0),
  near_expiry_days integer NOT NULL DEFAULT 90 CHECK (near_expiry_days >= 0),
  updated_at timestamptz NOT NULL DEFAULT now(),
  updated_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  PRIMARY KEY (hospital_id, branch_id)
);

CREATE TABLE IF NOT EXISTS ehospital.pharmacy_alerts (
  alert_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
  alert_type varchar(30) NOT NULL,
  medicine_id uuid REFERENCES ehospital.medicines ON DELETE RESTRICT,
  batch_id uuid REFERENCES ehospital.medicine_batches ON DELETE RESTRICT,
  message varchar(500) NOT NULL,
  delivery_status varchar(20) NOT NULL DEFAULT 'PENDING',
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (alert_type IN ('LOW_STOCK', 'NEAR_EXPIRY', 'EXPIRED', 'CONTROLLED_DISCREPANCY')),
  CHECK (delivery_status IN ('PENDING', 'IN_APP', 'DELIVERED'))
);
CREATE INDEX IF NOT EXISTS ix_pharmacy_alerts_scope
  ON ehospital.pharmacy_alerts(hospital_id, branch_id, created_at DESC);
