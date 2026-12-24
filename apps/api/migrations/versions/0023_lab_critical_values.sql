-- Phase 3.5 laboratory critical values (SRS 3.2.6, LAB-001).

CREATE TABLE IF NOT EXISTS ehospital.lab_critical_values (
  critical_value_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_result_id uuid NOT NULL REFERENCES ehospital.lab_results ON DELETE RESTRICT,
  lab_order_item_id uuid NOT NULL REFERENCES ehospital.lab_order_items ON DELETE RESTRICT,
  hospital_id uuid NOT NULL,
  branch_id uuid NOT NULL,
  parameter_id uuid NOT NULL REFERENCES ehospital.lab_parameters ON DELETE RESTRICT,
  value_numeric numeric(18,6),
  value_text text,
  unit varchar(40),
  status varchar(20) NOT NULL DEFAULT 'UNACKNOWLEDGED',
  acknowledged_by uuid REFERENCES ehospital.users,
  acknowledged_at timestamptz,
  acknowledged_note text,
  resolved_by uuid REFERENCES ehospital.users,
  resolved_at timestamptz,
  resolved_note text,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_lab_critical_values_result ON ehospital.lab_critical_values (lab_result_id);
CREATE INDEX IF NOT EXISTS ix_lab_critical_values_order_item ON ehospital.lab_critical_values (lab_order_item_id);
CREATE INDEX IF NOT EXISTS ix_lab_critical_values_hospital_branch ON ehospital.lab_critical_values (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS ix_lab_critical_values_status ON ehospital.lab_critical_values (status);

INSERT INTO ehospital.permissions (code, resource, action, description) VALUES
  ('lab:critical_read', 'lab_critical_value', 'read', 'Read laboratory critical values'),
  ('lab:critical_manage', 'lab_critical_value', 'manage', 'Create laboratory critical values'),
  ('lab:critical_acknowledge', 'lab_critical_value', 'acknowledge', 'Acknowledge and resolve laboratory critical values')
ON CONFLICT (code) DO NOTHING;