-- Phase 6.4 Approvals.
CREATE TABLE IF NOT EXISTS ehospital.approval_requests (
    approval_request_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
    request_type varchar(64) NOT NULL,
    entity_type varchar(64) NOT NULL,
    entity_id uuid,
    requested_amount_minor bigint,
    status varchar(32) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED','CANCELLED')),
    requested_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
    approved_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
    rejected_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
    reason text,
    decision_note text,
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz,
    deleted_at timestamptz,
    deleted_by uuid REFERENCES ehospital.users ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS ehospital.approval_matrix (
    matrix_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    request_type varchar(64) NOT NULL,
    min_amount_minor bigint NOT NULL DEFAULT 0,
    max_amount_minor bigint,
    required_role varchar(64) NOT NULL,
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_approval_requests_hospital_branch ON ehospital.approval_requests (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS idx_approval_requests_status ON ehospital.approval_requests (status);
CREATE INDEX IF NOT EXISTS idx_approval_requests_entity ON ehospital.approval_requests (entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_approval_matrix_hospital ON ehospital.approval_matrix (hospital_id, request_type);