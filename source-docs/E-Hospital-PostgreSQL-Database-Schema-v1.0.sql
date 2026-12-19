-- E-Hospital PostgreSQL Logical-to-Physical Starter Schema
-- Document: EHP-DB-001 | Version: 1.0 | Baseline: ERD v1.0 / PRD v1.0 / SRS v4.0
-- IMPORTANT: Review unresolved policy items before production (tenant model, MRN, tax, retention).
-- This is a deployable starter schema for R1 core domains, not a complete Enterprise V4 schema.
-- Target PostgreSQL 15+. Apply in a non-production environment first.
BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE SCHEMA IF NOT EXISTS ehospital;
SET search_path TO ehospital, public;

CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = now(); RETURN NEW; END; $$;

CREATE TABLE hospitals (
  hospital_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code varchar(30) NOT NULL UNIQUE,
  name varchar(200) NOT NULL,
  legal_name varchar(250),
  timezone varchar(64) NOT NULL DEFAULT 'Asia/Karachi',
  currency_code char(3) NOT NULL DEFAULT 'PKR',
  status varchar(20) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','INACTIVE')),
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE branches (
  branch_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  code varchar(30) NOT NULL, name varchar(200) NOT NULL,
  address text, phone varchar(40), status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(hospital_id, code), UNIQUE(hospital_id, branch_id)
);
CREATE TABLE departments (
  department_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL,
  code varchar(30) NOT NULL, name varchar(150) NOT NULL,
  department_type varchar(40), status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(hospital_id, branch_id) REFERENCES branches(hospital_id, branch_id),
  UNIQUE(branch_id, code), UNIQUE(hospital_id, department_id)
);

CREATE TABLE users (
  user_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  username varchar(100) NOT NULL, email varchar(254), mobile varchar(40),
  password_hash text NOT NULL, mfa_enabled boolean NOT NULL DEFAULT false,
  status varchar(20) NOT NULL DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE','LOCKED','DISABLED')),
  last_login_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(), UNIQUE(hospital_id, username), UNIQUE(hospital_id, user_id)
);
CREATE TABLE roles (
  role_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  code varchar(60) NOT NULL, name varchar(120) NOT NULL, description text,
  UNIQUE(hospital_id, code), UNIQUE(hospital_id, role_id)
);
CREATE TABLE permissions (
  permission_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code varchar(120) NOT NULL UNIQUE, resource varchar(80) NOT NULL, action varchar(40) NOT NULL,
  description text
);
CREATE TABLE user_roles (
  user_role_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL, user_id uuid NOT NULL, role_id uuid NOT NULL,
  effective_from timestamptz NOT NULL DEFAULT now(), effective_to timestamptz,
  assigned_by uuid REFERENCES users(user_id), created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(hospital_id,user_id) REFERENCES users(hospital_id,user_id),
  FOREIGN KEY(hospital_id,role_id) REFERENCES roles(hospital_id,role_id),
  CHECK(effective_to IS NULL OR effective_to > effective_from),
  UNIQUE(user_id,role_id,effective_from)
);
CREATE TABLE role_permissions (
  role_id uuid NOT NULL REFERENCES roles ON DELETE RESTRICT,
  permission_id uuid NOT NULL REFERENCES permissions ON DELETE RESTRICT,
  granted_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(role_id,permission_id)
);
CREATE TABLE staff (
  staff_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  user_id uuid UNIQUE REFERENCES users ON DELETE RESTRICT,
  employee_no varchar(50), full_name varchar(180) NOT NULL,
  department_id uuid REFERENCES departments ON DELETE RESTRICT,
  phone varchar(40), employment_status varchar(30) NOT NULL DEFAULT 'ACTIVE',
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(hospital_id,employee_no)
);
CREATE TABLE doctors (
  doctor_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  staff_id uuid NOT NULL UNIQUE REFERENCES staff ON DELETE RESTRICT,
  registration_no varchar(100), specialty varchar(120), qualification text,
  credential_expiry date, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE doctor_schedules (
  schedule_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  doctor_id uuid NOT NULL REFERENCES doctors ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  department_id uuid REFERENCES departments ON DELETE RESTRICT,
  weekday smallint NOT NULL CHECK(weekday BETWEEN 0 AND 6),
  start_time time NOT NULL, end_time time NOT NULL,
  slot_minutes smallint NOT NULL DEFAULT 15 CHECK(slot_minutes > 0),
  valid_from date NOT NULL, valid_to date,
  CHECK(end_time > start_time), CHECK(valid_to IS NULL OR valid_to >= valid_from)
);

CREATE TABLE patients (
  patient_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  mrn varchar(60) NOT NULL, first_name varchar(100) NOT NULL,
  middle_name varchar(100), last_name varchar(100),
  date_of_birth date, sex_at_registration varchar(30),
  cnic_encrypted bytea, cnic_search_hash bytea,
  deceased_at timestamptz, status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  created_by uuid REFERENCES users, created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(), version integer NOT NULL DEFAULT 1,
  UNIQUE(hospital_id,mrn)
);
CREATE INDEX ix_patients_name ON patients(hospital_id, lower(last_name), lower(first_name));
CREATE INDEX ix_patients_cnic_hash ON patients(hospital_id,cnic_search_hash);
CREATE TABLE patient_contacts (
  contact_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  contact_type varchar(20) NOT NULL CHECK(contact_type IN ('MOBILE','PHONE','EMAIL','ADDRESS')),
  contact_value text NOT NULL, is_primary boolean NOT NULL DEFAULT false,
  verified_at timestamptz, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE patient_consents (
  consent_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  consent_type varchar(60) NOT NULL, version varchar(30) NOT NULL,
  status varchar(20) NOT NULL CHECK(status IN ('GRANTED','DECLINED','WITHDRAWN')),
  channel varchar(30), captured_by uuid REFERENCES users,
  captured_at timestamptz NOT NULL DEFAULT now(), evidence_attachment_id uuid
);
CREATE TABLE guardians (
  guardian_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  guardian_patient_id uuid REFERENCES patients ON DELETE RESTRICT,
  guardian_name varchar(180), relationship varchar(40) NOT NULL,
  authority_type varchar(40), valid_from date, valid_to date,
  CHECK(guardian_patient_id IS NOT NULL OR guardian_name IS NOT NULL)
);
CREATE TABLE patient_merges (
  merge_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  source_patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  target_patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  reason text NOT NULL, merged_by uuid NOT NULL REFERENCES users,
  merged_at timestamptz NOT NULL DEFAULT now(), CHECK(source_patient_id <> target_patient_id),
  UNIQUE(source_patient_id)
);

CREATE TABLE service_catalog (
  service_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  code varchar(60) NOT NULL, name varchar(180) NOT NULL,
  category varchar(50) NOT NULL, department_id uuid REFERENCES departments,
  status varchar(20) NOT NULL DEFAULT 'ACTIVE', UNIQUE(hospital_id,code)
);
CREATE TABLE service_prices (
  service_price_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  service_id uuid NOT NULL REFERENCES service_catalog ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  payer_code varchar(60) NOT NULL DEFAULT 'SELF',
  amount numeric(18,2) NOT NULL CHECK(amount >= 0),
  effective_from date NOT NULL, effective_to date,
  CHECK(effective_to IS NULL OR effective_to >= effective_from)
);

CREATE TABLE appointments (
  appointment_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  doctor_id uuid REFERENCES doctors ON DELETE RESTRICT,
  schedule_id uuid REFERENCES doctor_schedules ON DELETE RESTRICT,
  appointment_at timestamptz NOT NULL, status varchar(24) NOT NULL DEFAULT 'BOOKED',
  booking_channel varchar(30) NOT NULL DEFAULT 'STAFF', notes text,
  created_by uuid REFERENCES users, created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_appointments_worklist ON appointments(branch_id,appointment_at,status);
CREATE TABLE patient_visits (
  visit_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  department_id uuid REFERENCES departments ON DELETE RESTRICT,
  appointment_id uuid REFERENCES appointments ON DELETE RESTRICT,
  visit_no varchar(60) NOT NULL, visit_type varchar(30) NOT NULL,
  status varchar(24) NOT NULL DEFAULT 'OPEN',
  checked_in_at timestamptz NOT NULL DEFAULT now(), closed_at timestamptz,
  created_by uuid REFERENCES users, UNIQUE(branch_id,visit_no)
);
CREATE INDEX ix_visits_patient_date ON patient_visits(patient_id,checked_in_at DESC);
CREATE TABLE opd_tokens (
  token_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  visit_id uuid NOT NULL REFERENCES patient_visits ON DELETE RESTRICT,
  department_id uuid REFERENCES departments, doctor_id uuid REFERENCES doctors,
  token_no varchar(30) NOT NULL, priority varchar(20) NOT NULL DEFAULT 'NORMAL',
  status varchar(24) NOT NULL DEFAULT 'WAITING',
  issued_at timestamptz NOT NULL DEFAULT now(), called_at timestamptz, completed_at timestamptz,
  UNIQUE(department_id,issued_at,token_no)
);

CREATE TABLE consultations (
  consultation_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  visit_id uuid NOT NULL REFERENCES patient_visits ON DELETE RESTRICT,
  doctor_id uuid NOT NULL REFERENCES doctors ON DELETE RESTRICT,
  note_text text, assessment text, plan text,
  status varchar(20) NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','FINAL')),
  finalized_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(), version integer NOT NULL DEFAULT 1
);
CREATE TABLE consultation_addenda (
  addendum_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  consultation_id uuid NOT NULL REFERENCES consultations ON DELETE RESTRICT,
  author_id uuid NOT NULL REFERENCES users, reason text NOT NULL, addendum_text text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE vital_signs (
  vital_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  consultation_id uuid REFERENCES consultations ON DELETE RESTRICT,
  visit_id uuid NOT NULL REFERENCES patient_visits ON DELETE RESTRICT,
  vital_type varchar(40) NOT NULL, value_numeric numeric(12,4),
  value_text varchar(100), unit varchar(30), measured_at timestamptz NOT NULL,
  measured_by uuid REFERENCES users
);
CREATE TABLE diagnoses (
  diagnosis_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  consultation_id uuid NOT NULL REFERENCES consultations ON DELETE RESTRICT,
  code_system varchar(30) NOT NULL DEFAULT 'ICD-10',
  diagnosis_code varchar(30) NOT NULL, description text NOT NULL,
  is_primary boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE medicines (
  medicine_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  code varchar(60) NOT NULL, generic_name varchar(180) NOT NULL,
  brand_name varchar(180), strength varchar(80), dosage_form varchar(80),
  controlled_drug boolean NOT NULL DEFAULT false, status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  UNIQUE(hospital_id,code)
);
CREATE TABLE medicine_batches (
  batch_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  medicine_id uuid NOT NULL REFERENCES medicines ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  batch_no varchar(100) NOT NULL, expiry_date date NOT NULL,
  quantity_on_hand numeric(14,3) NOT NULL DEFAULT 0 CHECK(quantity_on_hand >= 0),
  unit_cost numeric(18,4) NOT NULL DEFAULT 0 CHECK(unit_cost >= 0),
  status varchar(20) NOT NULL DEFAULT 'AVAILABLE',
  UNIQUE(medicine_id,branch_id,batch_no)
);
CREATE INDEX ix_medicine_batch_fefo ON medicine_batches(branch_id,medicine_id,expiry_date) WHERE status='AVAILABLE';
CREATE TABLE prescriptions (
  prescription_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  consultation_id uuid NOT NULL REFERENCES consultations ON DELETE RESTRICT,
  patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  prescriber_id uuid NOT NULL REFERENCES doctors ON DELETE RESTRICT,
  status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  prescribed_at timestamptz NOT NULL DEFAULT now(), valid_until date
);
CREATE TABLE prescription_items (
  prescription_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  prescription_id uuid NOT NULL REFERENCES prescriptions ON DELETE RESTRICT,
  medicine_id uuid NOT NULL REFERENCES medicines ON DELETE RESTRICT,
  dose varchar(100) NOT NULL, route varchar(50), frequency varchar(100),
  duration_days integer CHECK(duration_days IS NULL OR duration_days > 0),
  prescribed_quantity numeric(14,3) NOT NULL CHECK(prescribed_quantity > 0),
  instructions text
);
CREATE TABLE dispensings (
  dispensing_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  prescription_id uuid NOT NULL REFERENCES prescriptions ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  dispensed_by uuid NOT NULL REFERENCES users,
  status varchar(20) NOT NULL DEFAULT 'COMPLETED',
  dispensed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE dispensing_items (
  dispensing_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  dispensing_id uuid NOT NULL REFERENCES dispensings ON DELETE RESTRICT,
  prescription_item_id uuid NOT NULL REFERENCES prescription_items ON DELETE RESTRICT,
  batch_id uuid NOT NULL REFERENCES medicine_batches ON DELETE RESTRICT,
  quantity numeric(14,3) NOT NULL CHECK(quantity > 0)
);

CREATE TABLE lab_tests (
  lab_test_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  code varchar(60) NOT NULL, name varchar(180) NOT NULL,
  specimen_type varchar(80), department_id uuid REFERENCES departments,
  status varchar(20) NOT NULL DEFAULT 'ACTIVE', UNIQUE(hospital_id,code)
);
CREATE TABLE lab_parameters (
  parameter_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_test_id uuid NOT NULL REFERENCES lab_tests ON DELETE RESTRICT,
  code varchar(60) NOT NULL, name varchar(160) NOT NULL, data_type varchar(20) NOT NULL DEFAULT 'NUMERIC',
  unit varchar(40), UNIQUE(lab_test_id,code)
);
CREATE TABLE reference_ranges (
  reference_range_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  parameter_id uuid NOT NULL REFERENCES lab_parameters ON DELETE RESTRICT,
  age_min_days integer, age_max_days integer, sex varchar(20),
  low_value numeric(18,6), high_value numeric(18,6),
  critical_low numeric(18,6), critical_high numeric(18,6),
  effective_from date NOT NULL, effective_to date,
  CHECK(age_max_days IS NULL OR age_min_days IS NULL OR age_max_days >= age_min_days)
);
CREATE TABLE lab_orders (
  lab_order_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  visit_id uuid NOT NULL REFERENCES patient_visits ON DELETE RESTRICT,
  ordered_by uuid REFERENCES doctors, priority varchar(20) NOT NULL DEFAULT 'ROUTINE',
  status varchar(24) NOT NULL DEFAULT 'ORDERED', ordered_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE lab_order_items (
  lab_order_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_order_id uuid NOT NULL REFERENCES lab_orders ON DELETE RESTRICT,
  lab_test_id uuid NOT NULL REFERENCES lab_tests ON DELETE RESTRICT,
  status varchar(24) NOT NULL DEFAULT 'ORDERED'
);
CREATE TABLE lab_samples (
  sample_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_order_item_id uuid NOT NULL REFERENCES lab_order_items ON DELETE RESTRICT,
  barcode varchar(100) NOT NULL UNIQUE, specimen_type varchar(80) NOT NULL,
  status varchar(24) NOT NULL DEFAULT 'COLLECTED',
  collected_at timestamptz, received_at timestamptz, rejected_at timestamptz, rejection_reason text
);
CREATE TABLE lab_results (
  lab_result_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_order_item_id uuid NOT NULL REFERENCES lab_order_items ON DELETE RESTRICT,
  version_no integer NOT NULL DEFAULT 1, status varchar(20) NOT NULL DEFAULT 'DRAFT',
  entered_by uuid REFERENCES users, verified_by uuid REFERENCES users,
  entered_at timestamptz NOT NULL DEFAULT now(), verified_at timestamptz,
  UNIQUE(lab_order_item_id,version_no)
);
CREATE TABLE lab_result_items (
  result_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lab_result_id uuid NOT NULL REFERENCES lab_results ON DELETE RESTRICT,
  parameter_id uuid NOT NULL REFERENCES lab_parameters ON DELETE RESTRICT,
  value_numeric numeric(18,6), value_text text, unit varchar(40),
  abnormal_flag varchar(20), comment text
);

CREATE TABLE radiology_services (
  radiology_service_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  code varchar(60) NOT NULL, name varchar(180) NOT NULL, modality varchar(30),
  UNIQUE(hospital_id,code)
);
CREATE TABLE radiology_orders (
  radiology_order_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  visit_id uuid NOT NULL REFERENCES patient_visits ON DELETE RESTRICT,
  service_id uuid NOT NULL REFERENCES radiology_services ON DELETE RESTRICT,
  ordered_by uuid REFERENCES doctors, indication text,
  priority varchar(20) NOT NULL DEFAULT 'ROUTINE', status varchar(24) NOT NULL DEFAULT 'ORDERED',
  ordered_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE radiology_screenings (
  screening_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  radiology_order_id uuid NOT NULL REFERENCES radiology_orders ON DELETE RESTRICT,
  questionnaire jsonb NOT NULL, decision varchar(20) NOT NULL,
  reviewed_by uuid REFERENCES users, reviewed_at timestamptz, reason text
);
CREATE TABLE radiology_reports (
  radiology_report_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  radiology_order_id uuid NOT NULL REFERENCES radiology_orders ON DELETE RESTRICT,
  radiologist_id uuid REFERENCES doctors, report_text text,
  status varchar(20) NOT NULL DEFAULT 'DRAFT', approved_at timestamptz,
  version_no integer NOT NULL DEFAULT 1
);

CREATE TABLE suppliers (
  supplier_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  code varchar(50) NOT NULL, name varchar(180) NOT NULL,
  phone varchar(40), email varchar(254), status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  UNIQUE(hospital_id,code)
);
CREATE TABLE inventory_items (
  inventory_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  sku varchar(80) NOT NULL, name varchar(180) NOT NULL,
  category varchar(60), base_unit varchar(30) NOT NULL,
  reorder_level numeric(14,3) NOT NULL DEFAULT 0,
  status varchar(20) NOT NULL DEFAULT 'ACTIVE', UNIQUE(hospital_id,sku)
);
CREATE TABLE purchase_orders (
  purchase_order_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  supplier_id uuid NOT NULL REFERENCES suppliers ON DELETE RESTRICT,
  po_number varchar(60) NOT NULL, status varchar(24) NOT NULL DEFAULT 'DRAFT',
  requested_by uuid REFERENCES users, approved_by uuid REFERENCES users,
  ordered_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(branch_id,po_number)
);
CREATE TABLE purchase_order_items (
  po_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  purchase_order_id uuid NOT NULL REFERENCES purchase_orders ON DELETE RESTRICT,
  inventory_item_id uuid NOT NULL REFERENCES inventory_items ON DELETE RESTRICT,
  quantity numeric(14,3) NOT NULL CHECK(quantity > 0),
  unit_price numeric(18,4) NOT NULL CHECK(unit_price >= 0)
);
CREATE TABLE goods_receipts (
  goods_receipt_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  purchase_order_id uuid NOT NULL REFERENCES purchase_orders ON DELETE RESTRICT,
  grn_number varchar(60) NOT NULL UNIQUE, received_by uuid REFERENCES users,
  received_at timestamptz NOT NULL DEFAULT now(), status varchar(20) NOT NULL DEFAULT 'RECEIVED'
);
CREATE TABLE stock_transactions (
  stock_transaction_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  inventory_item_id uuid REFERENCES inventory_items ON DELETE RESTRICT,
  medicine_batch_id uuid REFERENCES medicine_batches ON DELETE RESTRICT,
  source_type varchar(50) NOT NULL, source_id uuid NOT NULL,
  quantity_in numeric(14,3) NOT NULL DEFAULT 0 CHECK(quantity_in >= 0),
  quantity_out numeric(14,3) NOT NULL DEFAULT 0 CHECK(quantity_out >= 0),
  reason text, performed_by uuid NOT NULL REFERENCES users,
  occurred_at timestamptz NOT NULL DEFAULT now(),
  idempotency_key varchar(120) NOT NULL UNIQUE,
  CHECK((inventory_item_id IS NOT NULL)::int + (medicine_batch_id IS NOT NULL)::int = 1),
  CHECK(quantity_in = 0 OR quantity_out = 0)
);
CREATE INDEX ix_stock_ledger_item_date ON stock_transactions(inventory_item_id,occurred_at DESC);
CREATE INDEX ix_stock_ledger_batch_date ON stock_transactions(medicine_batch_id,occurred_at DESC);

CREATE TABLE invoices (
  invoice_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  visit_id uuid REFERENCES patient_visits ON DELETE RESTRICT,
  invoice_number varchar(60) NOT NULL, status varchar(20) NOT NULL DEFAULT 'DRAFT',
  currency_code char(3) NOT NULL DEFAULT 'PKR',
  subtotal numeric(18,2) NOT NULL DEFAULT 0 CHECK(subtotal >= 0),
  discount_total numeric(18,2) NOT NULL DEFAULT 0 CHECK(discount_total >= 0),
  tax_total numeric(18,2) NOT NULL DEFAULT 0 CHECK(tax_total >= 0),
  grand_total numeric(18,2) NOT NULL DEFAULT 0 CHECK(grand_total >= 0),
  issued_at timestamptz, created_by uuid REFERENCES users,
  created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(branch_id,invoice_number)
);
CREATE TABLE invoice_items (
  invoice_item_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  invoice_id uuid NOT NULL REFERENCES invoices ON DELETE RESTRICT,
  service_id uuid REFERENCES service_catalog ON DELETE RESTRICT,
  source_type varchar(50), source_id uuid,
  description text NOT NULL, quantity numeric(14,3) NOT NULL CHECK(quantity > 0),
  unit_price numeric(18,2) NOT NULL CHECK(unit_price >= 0),
  discount_amount numeric(18,2) NOT NULL DEFAULT 0 CHECK(discount_amount >= 0),
  tax_amount numeric(18,2) NOT NULL DEFAULT 0 CHECK(tax_amount >= 0),
  line_total numeric(18,2) NOT NULL CHECK(line_total >= 0)
);
CREATE TABLE cashier_shifts (
  cashier_shift_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  cashier_id uuid NOT NULL REFERENCES users,
  opened_at timestamptz NOT NULL DEFAULT now(), closed_at timestamptz,
  opening_float numeric(18,2) NOT NULL DEFAULT 0,
  expected_total numeric(18,2), counted_total numeric(18,2), variance_reason text,
  status varchar(20) NOT NULL DEFAULT 'OPEN'
);
CREATE TABLE payments (
  payment_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  invoice_id uuid REFERENCES invoices ON DELETE RESTRICT,
  patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  cashier_shift_id uuid REFERENCES cashier_shifts ON DELETE RESTRICT,
  receipt_number varchar(60) NOT NULL UNIQUE,
  payment_method varchar(30) NOT NULL, amount numeric(18,2) NOT NULL CHECK(amount > 0),
  external_reference varchar(120), status varchar(20) NOT NULL DEFAULT 'CAPTURED',
  idempotency_key varchar(120) NOT NULL UNIQUE,
  received_by uuid NOT NULL REFERENCES users, received_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE advances (
  advance_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  patient_id uuid NOT NULL REFERENCES patients ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES branches ON DELETE RESTRICT,
  receipt_number varchar(60) NOT NULL UNIQUE,
  amount_received numeric(18,2) NOT NULL CHECK(amount_received > 0),
  amount_remaining numeric(18,2) NOT NULL CHECK(amount_remaining >= 0),
  received_at timestamptz NOT NULL DEFAULT now(), received_by uuid NOT NULL REFERENCES users
);
CREATE TABLE approval_requests (
  approval_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  request_type varchar(50) NOT NULL, entity_type varchar(60) NOT NULL, entity_id uuid NOT NULL,
  requested_by uuid NOT NULL REFERENCES users, approved_by uuid REFERENCES users,
  reason text NOT NULL, status varchar(20) NOT NULL DEFAULT 'PENDING',
  requested_at timestamptz NOT NULL DEFAULT now(), decided_at timestamptz,
  CHECK(approved_by IS NULL OR approved_by <> requested_by)
);
CREATE TABLE credit_notes (
  credit_note_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  invoice_id uuid NOT NULL REFERENCES invoices ON DELETE RESTRICT,
  credit_note_number varchar(60) NOT NULL UNIQUE, amount numeric(18,2) NOT NULL CHECK(amount > 0),
  reason text NOT NULL, approved_by uuid REFERENCES users,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE refunds (
  refund_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  payment_id uuid NOT NULL REFERENCES payments ON DELETE RESTRICT,
  amount numeric(18,2) NOT NULL CHECK(amount > 0), reason text NOT NULL,
  status varchar(20) NOT NULL DEFAULT 'REQUESTED',
  requested_by uuid NOT NULL REFERENCES users, approved_by uuid REFERENCES users,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE notification_templates (
  template_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code varchar(80) NOT NULL, version integer NOT NULL,
  channel varchar(20) NOT NULL, language_code varchar(10) NOT NULL DEFAULT 'en',
  subject varchar(200), body text NOT NULL, active boolean NOT NULL DEFAULT true,
  UNIQUE(code,version,channel,language_code)
);
CREATE TABLE notifications (
  notification_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  patient_id uuid REFERENCES patients ON DELETE RESTRICT,
  user_id uuid REFERENCES users ON DELETE RESTRICT,
  template_id uuid REFERENCES notification_templates ON DELETE RESTRICT,
  channel varchar(20) NOT NULL, destination_masked varchar(120),
  status varchar(24) NOT NULL DEFAULT 'QUEUED', provider_reference varchar(120),
  created_at timestamptz NOT NULL DEFAULT now(), delivered_at timestamptz, failure_code varchar(80)
);
CREATE TABLE attachments (
  attachment_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES hospitals ON DELETE RESTRICT,
  owner_type varchar(60) NOT NULL, owner_id uuid NOT NULL,
  storage_key text NOT NULL UNIQUE, original_filename text,
  mime_type varchar(120) NOT NULL, size_bytes bigint NOT NULL CHECK(size_bytes >= 0),
  checksum_sha256 char(64) NOT NULL, classification varchar(30) NOT NULL DEFAULT 'SENSITIVE',
  uploaded_by uuid NOT NULL REFERENCES users, uploaded_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE audit_logs (
  audit_id bigserial PRIMARY KEY,
  hospital_id uuid REFERENCES hospitals ON DELETE RESTRICT,
  branch_id uuid REFERENCES branches ON DELETE RESTRICT,
  actor_user_id uuid REFERENCES users ON DELETE RESTRICT,
  action varchar(80) NOT NULL, entity_type varchar(80) NOT NULL, entity_id uuid,
  reason text, before_data jsonb, after_data jsonb,
  correlation_id uuid, source_ip inet, occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_entity_time ON audit_logs(entity_type,entity_id,occurred_at DESC);
CREATE INDEX ix_audit_actor_time ON audit_logs(actor_user_id,occurred_at DESC);
CREATE TABLE break_glass_events (
  break_glass_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users, patient_id uuid NOT NULL REFERENCES patients,
  reason text NOT NULL, started_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL, reviewed_by uuid REFERENCES users,
  reviewed_at timestamptz, review_outcome varchar(30),
  CHECK(expires_at > started_at)
);
CREATE TABLE outbox_events (
  event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  aggregate_type varchar(80) NOT NULL, aggregate_id uuid NOT NULL,
  event_type varchar(120) NOT NULL, event_version integer NOT NULL DEFAULT 1,
  payload jsonb NOT NULL, occurred_at timestamptz NOT NULL DEFAULT now(),
  published_at timestamptz, retry_count integer NOT NULL DEFAULT 0,
  last_error text
);
CREATE INDEX ix_outbox_unpublished ON outbox_events(occurred_at) WHERE published_at IS NULL;

-- Apply updated_at triggers to mutable master/workflow tables.
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['hospitals','branches','departments','users','staff','patients','appointments','consultations'] LOOP
    EXECUTE format('CREATE TRIGGER %I_set_updated_at BEFORE UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION set_updated_at()', t, t);
  END LOOP;
END $$;

-- Enterprise V4 domains are intentionally not created in this R1 starter migration.
-- Add separately approved migrations for IPD, ER, Nursing, OT/CSSD, ICU, Blood Bank,
-- Finance ERP, RCM, HR/Payroll, Facilities, QMS and workflow/document governance.

COMMIT;

-- Production hardening checklist:
-- 1. Add row-level security policies after tenancy and branch authorization rules are approved.
-- 2. Restrict direct UPDATE/DELETE on clinical, audit, payment and stock-ledger tables.
-- 3. Add dedicated database roles (migration_owner, app_runtime, reporting_readonly, audit_writer).
-- 4. Implement encryption/decryption and deterministic lookup hashing for protected identifiers.
-- 5. Add domain-specific status transition constraints/triggers and reconciliation jobs.
-- 6. Validate FK/index strategy with real workload and EXPLAIN ANALYZE.
