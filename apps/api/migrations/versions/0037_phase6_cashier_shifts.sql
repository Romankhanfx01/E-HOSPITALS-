-- Phase 6.5 Cashier shifts.
CREATE TABLE IF NOT EXISTS ehospital.cashier_shifts (
    shift_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
    branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
    cashier_id uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
    opening_float_minor bigint NOT NULL DEFAULT 0 CHECK (opening_float_minor >= 0),
    closing_float_minor bigint,
    expected_closing_minor bigint,
    variance_minor bigint,
    status varchar(32) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','CLOSED','RECONCILED')),
    currency varchar(8) NOT NULL DEFAULT 'PKR',
    opened_at timestamptz NOT NULL DEFAULT now(),
    closed_at timestamptz,
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    created_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
    updated_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    deleted_by uuid REFERENCES ehospital.users ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_cashier_shifts_hospital_branch ON ehospital.cashier_shifts (hospital_id, branch_id);
CREATE INDEX IF NOT EXISTS idx_cashier_shifts_cashier ON ehospital.cashier_shifts (cashier_id);
CREATE INDEX IF NOT EXISTS idx_cashier_shifts_status ON ehospital.cashier_shifts (status);