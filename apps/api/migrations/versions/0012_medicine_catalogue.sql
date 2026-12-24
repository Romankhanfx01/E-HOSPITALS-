-- Phase 2.4 medicine catalogue only. No batches, stock, dispensing, or prescribing.
INSERT INTO ehospital.permissions (code,resource,action,description) VALUES
 ('medicine:read','medicine','read','View medicine catalogue'),
 ('medicine:manage','medicine','manage','Create, update, and deactivate catalogue medicines') ON CONFLICT (code) DO NOTHING;
CREATE TABLE IF NOT EXISTS ehospital.medicines (
 medicine_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
 code varchar(60) NOT NULL, generic_name varchar(180) NOT NULL, brand_name varchar(180), strength varchar(80), dosage_form varchar(80), unit varchar(40) NOT NULL DEFAULT 'UNIT', status varchar(20) NOT NULL DEFAULT 'ACTIVE', created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(hospital_id,code), CHECK(status IN ('ACTIVE','INACTIVE'))
);
CREATE TABLE IF NOT EXISTS ehospital.medicine_branch_scope (medicine_id uuid NOT NULL REFERENCES ehospital.medicines ON DELETE CASCADE, branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT, PRIMARY KEY(medicine_id,branch_id));
CREATE INDEX IF NOT EXISTS ix_medicines_search ON ehospital.medicines(hospital_id, status, code, generic_name);
