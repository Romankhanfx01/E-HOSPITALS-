-- Phase 3.3 laboratory samples (SRS 3.2.6, LAB-001).

CREATE TABLE IF NOT EXISTS ehospital.lab_samples (
  sample_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_order_item_id uuid NOT NULL REFERENCES ehospital.lab_order_items ON DELETE RESTRICT,
  barcode varchar(100) NOT NULL UNIQUE,
  specimen_type varchar(80) NOT NULL,
  status varchar(24) NOT NULL DEFAULT 'COLLECTED',
  collected_at timestamptz,
  received_at timestamptz,
  rejected_at timestamptz,
  rejection_reason text,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_lab_samples_order_item ON ehospital.lab_samples (lab_order_item_id);

INSERT INTO ehospital.permissions (code, resource, action, description) VALUES
  ('lab:sample_read', 'lab_sample', 'read', 'Read laboratory samples'),
  ('lab:sample_manage', 'lab_sample', 'manage', 'Collect/reject/receive laboratory samples')
ON CONFLICT (code) DO NOTHING;