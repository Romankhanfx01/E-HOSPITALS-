CREATE TABLE IF NOT EXISTS ehospital.orders (
 order_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
 branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
 patient_id uuid NOT NULL REFERENCES ehospital.patients ON DELETE RESTRICT,
 encounter_id uuid REFERENCES ehospital.patient_visits ON DELETE RESTRICT,
 kind varchar(20) NOT NULL CHECK (kind IN ('LAB','RADIOLOGY')),
 lines jsonb NOT NULL CHECK (jsonb_typeof(lines) = 'array' AND jsonb_array_length(lines) > 0),
 indication text, priority varchar(20) NOT NULL, status varchar(20) NOT NULL DEFAULT 'CREATED',
 payment_status varchar(30) NOT NULL CHECK (payment_status IN ('NOT_REQUIRED','PENDING','PAID','CREDIT_AUTHORIZED')),
 override_reason text, created_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
 created_at timestamptz NOT NULL DEFAULT now(),
 CHECK (override_reason IS NOT NULL OR payment_status <> 'CREDIT_AUTHORIZED')
);
CREATE INDEX IF NOT EXISTS ix_orders_scope ON ehospital.orders (hospital_id, branch_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_orders_patient ON ehospital.orders (hospital_id, branch_id, patient_id, created_at DESC);
ALTER TABLE ehospital.orders ADD CONSTRAINT orders_encounter_scope_fk
 FOREIGN KEY (hospital_id, branch_id, encounter_id) REFERENCES ehospital.patient_visits (hospital_id, branch_id, visit_id);
