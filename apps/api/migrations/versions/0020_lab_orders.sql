-- Phase 3.2 laboratory orders (SRS 3.2.6, LAB-001).
-- The starter schema already defines lab_orders/lab_order_items, so this
-- migration extends them in place instead of recreating them (idempotent).

ALTER TABLE ehospital.lab_orders
  ADD COLUMN IF NOT EXISTS hospital_id uuid,
  ADD COLUMN IF NOT EXISTS branch_id uuid,
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1;

-- Backfill tenancy from the visit so pre-existing orders keep working.
UPDATE ehospital.lab_orders o
SET hospital_id = v.hospital_id,
    branch_id = v.branch_id
FROM ehospital.patient_visits v
WHERE v.visit_id = o.visit_id
  AND (o.hospital_id IS NULL OR o.branch_id IS NULL);

ALTER TABLE ehospital.lab_orders
  ALTER COLUMN hospital_id SET NOT NULL,
  ALTER COLUMN branch_id SET NOT NULL;

CREATE INDEX IF NOT EXISTS ix_lab_orders_hospital_branch
  ON ehospital.lab_orders (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS ix_lab_orders_visit
  ON ehospital.lab_orders (visit_id);

INSERT INTO ehospital.permissions (code, resource, action, description) VALUES
  ('lab:order_read', 'lab_order', 'read', 'Read laboratory orders'),
  ('lab:order_manage', 'lab_order', 'manage', 'Create and manage laboratory orders')
ON CONFLICT (code) DO NOTHING;