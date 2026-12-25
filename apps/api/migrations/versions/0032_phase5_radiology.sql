-- Phase 5 Radiology: radiology_records table + permissions.
-- Soft delete only: deleted_at/deleted_by preserve the row for auditability.
CREATE TABLE IF NOT EXISTS ehospital.radiology_records (
    radiology_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
    patient_id uuid NOT NULL REFERENCES ehospital.patients ON DELETE RESTRICT,
    doctor_id uuid REFERENCES ehospital.doctors ON DELETE SET NULL,
    test_type varchar(32) NOT NULL CHECK (test_type IN ('XRAY', 'ULTRASOUND')),
    test_name varchar(255) NOT NULL,
    report_text text,
    status varchar(32) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'REPORTED', 'REFUNDED')),
    invoice_id uuid,
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    created_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
    updated_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    deleted_by uuid REFERENCES ehospital.users ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_radiology_records_hospital_branch
    ON ehospital.radiology_records (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS idx_radiology_records_patient
    ON ehospital.radiology_records (patient_id);
CREATE INDEX IF NOT EXISTS idx_radiology_records_status
    ON ehospital.radiology_records (status);
CREATE INDEX IF NOT EXISTS idx_radiology_records_active
    ON ehospital.radiology_records (hospital_id, branch_id, created_at DESC)
    WHERE deleted_at IS NULL;

-- Permissions (RBAC grants applied by 0032_phase5_radiology.py)
INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('radiology:read', 'radiology', 'read', 'View radiology test entries and reports'),
  ('radiology:manage', 'radiology', 'manage', 'Create and soft-delete radiology test entries'),
  ('radiology:report', 'radiology', 'report', 'Enter X-Ray and ultrasound reports'),
  ('radiology:refund', 'radiology', 'refund', 'Process radiology refunds')
ON CONFLICT (code) DO NOTHING;

INSERT INTO ehospital.role_permissions (role_id, permission_id)
SELECT r.role_id, p.permission_id
FROM ehospital.roles r
CROSS JOIN ehospital.permissions p
WHERE r.code = 'demo_admin' AND p.code LIKE 'radiology:%'
ON CONFLICT DO NOTHING;

INSERT INTO ehospital.role_permissions (role_id, permission_id)
SELECT r.role_id, p.permission_id
FROM ehospital.roles r
CROSS JOIN ehospital.permissions p
WHERE r.code = 'demo_doctor' AND p.code IN ('radiology:read', 'radiology:report')
ON CONFLICT DO NOTHING;
