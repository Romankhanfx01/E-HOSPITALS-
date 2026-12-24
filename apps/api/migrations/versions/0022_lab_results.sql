-- Phase 3.4 laboratory results (SRS 3.2.6, LAB-001).
-- The starter schema already defines lab_results/lab_result_items; extend them.

ALTER TABLE ehospital.lab_results
  ADD COLUMN IF NOT EXISTS hospital_id uuid,
  ADD COLUMN IF NOT EXISTS branch_id uuid,
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

-- Backfill tenancy from the order item's order.
UPDATE ehospital.lab_results r
SET hospital_id = o.hospital_id,
    branch_id = o.branch_id
FROM ehospital.lab_order_items oi
JOIN ehospital.lab_orders o ON o.lab_order_id = oi.lab_order_id
WHERE oi.lab_order_item_id = r.lab_order_item_id
  AND (r.hospital_id IS NULL OR r.branch_id IS NULL);

ALTER TABLE ehospital.lab_results
  ALTER COLUMN hospital_id SET NOT NULL,
  ALTER COLUMN branch_id SET NOT NULL;

ALTER TABLE ehospital.lab_result_items
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS ix_lab_results_order_item
  ON ehospital.lab_results (lab_order_item_id);
CREATE INDEX IF NOT EXISTS ix_lab_results_hospital_branch
  ON ehospital.lab_results (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS ix_lab_result_items_result
  ON ehospital.lab_result_items (lab_result_id);

INSERT INTO ehospital.permissions (code, resource, action, description) VALUES
  ('lab:result_read', 'lab_result', 'read', 'Read laboratory results'),
  ('lab:result_enter', 'lab_result', 'enter', 'Enter laboratory results'),
  ('lab:result_verify', 'lab_result', 'verify', 'Verify laboratory results'),
  ('lab:result_amend', 'lab_result', 'amend', 'Amend laboratory results')
ON CONFLICT (code) DO NOTHING;