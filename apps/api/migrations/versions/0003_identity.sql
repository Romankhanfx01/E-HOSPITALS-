-- Identity extensions for Phase 1 (synthetic schema only; no patient data).

-- Extended user fields needed by authentication flows.
ALTER TABLE ehospital.users
  ADD COLUMN IF NOT EXISTS full_name varchar(180),
  ADD COLUMN IF NOT EXISTS branch_id uuid,
  ADD COLUMN IF NOT EXISTS failed_login_attempts integer NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS totp_secret text,
  ADD COLUMN IF NOT EXISTS totp_enrolled_at timestamptz,
  ADD COLUMN IF NOT EXISTS must_change_password boolean NOT NULL DEFAULT false;

ALTER TABLE ehospital.users
  DROP CONSTRAINT IF EXISTS users_failed_login_attempts_check;
ALTER TABLE ehospital.users
  ADD CONSTRAINT users_failed_login_attempts_check
  CHECK (failed_login_attempts >= 0 AND failed_login_attempts <= 5);

-- Roles stay per-hospital (user_roles has FK (hospital_id, role_id)).
-- is_system_role marks built-in roles whose permissions only a Super Admin edits.
ALTER TABLE ehospital.roles
  ADD COLUMN IF NOT EXISTS is_system_role boolean NOT NULL DEFAULT false;

-- Sessions with refresh-token rotation, reuse detection and revocation.
CREATE TABLE IF NOT EXISTS ehospital.sessions (
  session_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES ehospital.users ON DELETE CASCADE,
  hospital_id uuid NOT NULL,
  family_id uuid NOT NULL DEFAULT gen_random_uuid(),
  refresh_token_hash varchar(64) NOT NULL UNIQUE,
  user_agent text,
  ip_address inet,
  created_at timestamptz NOT NULL DEFAULT now(),
  last_used_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  revoked_at timestamptz,
  revoked_reason varchar(50),
  CHECK (expires_at > created_at)
);
CREATE INDEX IF NOT EXISTS sessions_user_active_idx
  ON ehospital.sessions (user_id) WHERE revoked_at IS NULL;
CREATE INDEX IF NOT EXISTS sessions_family_idx
  ON ehospital.sessions (family_id);

-- Immutable login history (append-only by application convention).
CREATE TABLE IF NOT EXISTS ehospital.login_history (
  login_id bigserial PRIMARY KEY,
  hospital_id uuid,
  user_id uuid REFERENCES ehospital.users ON DELETE SET NULL,
  success boolean NOT NULL,
  ip_address inet,
  user_agent text,
  mfa_used boolean NOT NULL DEFAULT false,
  failure_reason varchar(50),
  occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS login_history_user_time_idx
  ON ehospital.login_history (user_id, occurred_at DESC);

-- User ↔ department assignments.
CREATE TABLE IF NOT EXISTS ehospital.user_departments (
  user_department_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL,
  user_id uuid NOT NULL,
  department_id uuid NOT NULL,
  is_primary boolean NOT NULL DEFAULT false,
  assigned_at timestamptz NOT NULL DEFAULT now(),
  assigned_by uuid REFERENCES ehospital.users(user_id),
  FOREIGN KEY (hospital_id, user_id) REFERENCES ehospital.users(hospital_id, user_id),
  FOREIGN KEY (hospital_id, department_id) REFERENCES ehospital.departments(hospital_id, department_id),
  UNIQUE (user_id, department_id)
);

-- Global permission catalogue (no PHI, no tenant data).
INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('patient:read', 'patient', 'read', 'View patient records'),
  ('patient:write', 'patient', 'write', 'Create and update patient records'),
  ('patient:merge', 'patient', 'merge', 'Merge duplicate patients'),
  ('patient:export', 'patient', 'export', 'Export patient data'),
  ('appointment:create', 'appointment', 'create', 'Book appointments'),
  ('appointment:read', 'appointment', 'read', 'View appointments'),
  ('appointment:update', 'appointment', 'update', 'Reschedule appointments'),
  ('appointment:cancel', 'appointment', 'cancel', 'Cancel appointments'),
  ('opd:token', 'opd', 'token', 'Issue OPD tokens'),
  ('opd:consult', 'opd', 'consult', 'Record consultations'),
  ('lab:order', 'lab', 'order', 'Order lab tests'),
  ('lab:read', 'lab', 'read', 'View lab orders and results'),
  ('lab:result', 'lab', 'result', 'Enter lab results'),
  ('radiology:order', 'radiology', 'order', 'Order radiology services'),
  ('radiology:read', 'radiology', 'read', 'View radiology orders and reports'),
  ('pharmacy:dispense', 'pharmacy', 'dispense', 'Dispense medicines'),
  ('pharmacy:stock', 'pharmacy', 'stock', 'Manage pharmacy stock'),
  ('billing:read', 'billing', 'read', 'View invoices and payments'),
  ('billing:invoice', 'billing', 'invoice', 'Create invoices'),
  ('billing:approve_discount', 'billing', 'approve_discount', 'Approve discounts'),
  ('user:manage', 'user', 'manage', 'Manage users and accounts'),
  ('role:manage', 'role', 'manage', 'Manage roles and permissions'),
  ('organization:read', 'organization', 'read', 'View organization structure'),
  ('organization:manage', 'organization', 'manage', 'Manage hospitals and branches'),
  ('audit:read', 'audit', 'read', 'Search audit trail'),
  ('report:read', 'report', 'read', 'View reports'),
  ('report:export', 'report', 'export', 'Export reports')
ON CONFLICT (code) DO NOTHING;
