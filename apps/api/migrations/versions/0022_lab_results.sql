-- Phase 3.4 laboratory results (SRS 3.2.6, LAB-001).

CREATE TABLE IF NOT EXISTS ehospital.lab_results (
  lab_result_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_order_item_id uuid NOT NULL REFERENCES ehospital.lab_order_items ON DELETE RESTRICT,
  hospital_id uuid NOT NULL,
  branch_id uuid NOT NULL,
  version_no integer NOT NULL DEFAULT 1,
  status varchar(20) NOT NULL DEFAULT 'DRAFT',
  entered_by uuid REFERENCES ehospital.users,
  verified_by uuid REFERENCES ehospital.users,
  entered_at timestamptz NOT NULL DEFAULT now(),
  verified_at timestamptz,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(lab_order_item_id, version_no)
);

CREATE TABLE IF NOT EXISTS ehospital.lab_result_items (
  result_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_result_id uuid NOT NULL REFERENCES ehospital.lab_results ON DELETE RESTRICT,
  parameter_id uuid NOT NULL REFERENCES ehospital.lab_parameters ON DELETE RESTRICT,
  value_numeric numeric(18,6),
  value_text text,
  unit varchar(40),
  abnormal_flag varchar(20),
  comment text,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_lab_results_order_item ON ehospital.lab_results (lab_order_item_id);
CREATE INDEX IF NOT EXISTS ix_lab_results_hospital_branch ON ehospital.lab_results (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS ix_lab_result_items_result ON ehospital.lab_result_items (lab_result_id);

INSERT INTO ehospital.permissions (code, resource, action, description) VALUES
  ('lab:result_read', 'lab_result', 'read', 'Read laboratory results'),
  ('lab:result_enter', 'lab_result', 'enter', 'Enter laboratory results'),
  ('lab:result_verify', 'lab_result', 'verify', 'Verify laboratory results'),
  ('lab:result_amend', 'lab_result', 'amend', 'Amend laboratory results')
ON CONFLICT (code) DO NOTHING;
