-- Phase 6.1 Charge capture: billable event inbox.
CREATE TABLE IF NOT EXISTS ehospital.charge_events (
    charge_event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
    patient_id uuid REFERENCES ehospital.patients ON DELETE SET NULL,
    source_module varchar(64) NOT NULL,
    source_aggregate_id uuid,
    event_type varchar(128) NOT NULL,
    amount_minor bigint NOT NULL DEFAULT 0,
    currency varchar(8) NOT NULL DEFAULT 'PKR',
    status varchar(32) NOT NULL DEFAULT 'UNBILLED' CHECK (status IN ('UNBILLED', 'BILLED', 'VOID')),
    idempotency_key varchar(120) NOT NULL,
    invoice_id uuid,
    billed_at timestamptz,
    billed_by uuid REFERENCES ehospital.users ON DELETE SET NULL,
    created_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    deleted_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
    UNIQUE (idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_charge_events_hospital_branch
    ON ehospital.charge_events (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS idx_charge_events_status
    ON ehospital.charge_events (status);
CREATE INDEX IF NOT EXISTS idx_charge_events_patient
    ON ehospital.charge_events (patient_id);
CREATE INDEX IF NOT EXISTS idx_charge_events_active
    ON ehospital.charge_events (hospital_id, branch_id, created_at DESC)
    WHERE deleted_at IS NULL;

INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('billing:read', 'billing', 'read', 'View charge events and invoices'),
  ('billing:manage', 'billing', 'manage', 'Ingest and void charge events')
ON CONFLICT (code) DO NOTHING;

INSERT INTO ehospital.role_permissions (role_id, permission_id)
SELECT r.role_id, p.permission_id
FROM ehospital.roles r
CROSS JOIN ehospital.permissions p
WHERE r.code = 'demo_admin' AND p.code LIKE 'billing:%'
ON CONFLICT DO NOTHING;
PYEOF