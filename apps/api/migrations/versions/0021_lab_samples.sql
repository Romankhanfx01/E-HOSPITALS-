-- Phase 3.3 laboratory samples (SRS 3.2.6, LAB-001).
-- The starter schema already defines lab_samples, so extend it in place.

ALTER TABLE ehospital.lab_samples
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS ix_lab_samples_order_item
  ON ehospital.lab_samples (lab_order_item_id);

INSERT INTO ehospital.permissions (code, resource, action, description) VALUES
  ('lab:sample_read', 'lab_sample', 'read', 'Read laboratory samples'),
  ('lab:sample_manage', 'lab_sample', 'manage', 'Collect/reject/receive laboratory samples')
ON CONFLICT (code) DO NOTHING;