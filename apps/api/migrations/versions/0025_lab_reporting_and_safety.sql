-- Phase 3.4/3.5 completion (SRS §3.2.6, LAB-004..LAB-009).
-- Effective reference-range snapshots, automatic H/L and delta flags, immutable
-- amendment lineage with mandatory reason, verified-only publish views,
-- critical alert delivery/notification log, escalation dashboard, and PDF reports.

INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('lab:publish_read', 'lab_result', 'publish_read', 'Read verified/approved published laboratory results'),
  ('lab:report_read', 'lab_report', 'read', 'Read, download and authenticity-check laboratory PDF reports'),
  ('lab:notification_read', 'lab_notification', 'read', 'Read and acknowledge in-app laboratory notifications'),
  ('lab:critical_escalation_read', 'lab_critical_value', 'escalation_read', 'View unacknowledged critical-value escalation dashboard')
ON CONFLICT (code) DO NOTHING;

-- Optional per-parameter delta check threshold (percent change from previous verified value).
ALTER TABLE ehospital.lab_parameters
  ADD COLUMN IF NOT EXISTS delta_check_pct numeric(6,2);

ALTER TABLE ehospital.lab_results
  ADD COLUMN IF NOT EXISTS amendment_reason text,
  ADD COLUMN IF NOT EXISTS amended_from_result_id uuid REFERENCES ehospital.lab_results ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS ordering_doctor_id uuid REFERENCES ehospital.doctors ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS published_at timestamptz;

-- Effective range / critical-limit snapshots recorded when a result is verified
-- so later catalogue edits never silently rewrite historical reports.
ALTER TABLE ehospital.lab_result_items
  ADD COLUMN IF NOT EXISTS reference_range_id uuid REFERENCES ehospital.reference_ranges ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS reference_range_low numeric(18,6),
  ADD COLUMN IF NOT EXISTS reference_range_high numeric(18,6),
  ADD COLUMN IF NOT EXISTS critical_low numeric(18,6),
  ADD COLUMN IF NOT EXISTS critical_high numeric(18,6),
  ADD COLUMN IF NOT EXISTS reference_range_text varchar(80),
  ADD COLUMN IF NOT EXISTS delta_flag varchar(24),
  ADD COLUMN IF NOT EXISTS delta_previous_value numeric(18,6),
  ADD COLUMN IF NOT EXISTS delta_previous_result_id uuid REFERENCES ehospital.lab_results ON DELETE RESTRICT;

CREATE INDEX IF NOT EXISTS ix_lab_results_published
  ON ehospital.lab_results (hospital_id, branch_id, status, published_at DESC);
CREATE INDEX IF NOT EXISTS ix_lab_results_amended_from
  ON ehospital.lab_results (amended_from_result_id);
CREATE INDEX IF NOT EXISTS ix_lab_result_items_parameter
  ON ehospital.lab_result_items (parameter_id);

CREATE TABLE IF NOT EXISTS ehospital.lab_reports (
  lab_report_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  report_no varchar(60) NOT NULL UNIQUE,
  lab_result_id uuid NOT NULL REFERENCES ehospital.lab_results ON DELETE RESTRICT,
  lab_order_item_id uuid NOT NULL REFERENCES ehospital.lab_order_items ON DELETE RESTRICT,
  lab_order_id uuid NOT NULL REFERENCES ehospital.lab_orders ON DELETE RESTRICT,
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
  patient_id uuid NOT NULL REFERENCES ehospital.patients ON DELETE RESTRICT,
  sample_id uuid REFERENCES ehospital.lab_samples ON DELETE RESTRICT,
  verified_by uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
  verified_at timestamptz NOT NULL,
  collected_at timestamptz,
  reported_at timestamptz NOT NULL DEFAULT now(),
  is_amended boolean NOT NULL DEFAULT false,
  amendment_reason text,
  supersedes_report_id uuid REFERENCES ehospital.lab_reports ON DELETE RESTRICT,
  authenticity_code varchar(64) NOT NULL,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT lab_reports_version_check CHECK (version > 0),
  CONSTRAINT lab_reports_authenticity_check CHECK (char_length(authenticity_code) >= 16),
  CONSTRAINT lab_reports_amendment_check CHECK (
    NOT is_amended OR (amendment_reason IS NOT NULL AND btrim(amendment_reason) <> '')
  )
);

CREATE INDEX IF NOT EXISTS ix_lab_reports_scope
  ON ehospital.lab_reports (hospital_id, branch_id, reported_at DESC);
CREATE INDEX IF NOT EXISTS ix_lab_reports_order_item
  ON ehospital.lab_reports (lab_order_item_id, reported_at DESC);
CREATE INDEX IF NOT EXISTS ix_lab_reports_result
  ON ehospital.lab_reports (lab_result_id);

-- Delivery log for immediate critical-value alerts (in-app, SMS, call log).
-- No live SMS gateway is assumed: undelivered channels are recorded as PENDING
-- with an explicit detail rather than falsely claiming delivery.
CREATE TABLE IF NOT EXISTS ehospital.lab_critical_alert_deliveries (
  alert_delivery_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  critical_value_id uuid NOT NULL REFERENCES ehospital.lab_critical_values ON DELETE RESTRICT,
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
  channel varchar(20) NOT NULL,
  recipient_user_id uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  recipient_name varchar(180),
  recipient_contact varchar(80),
  status varchar(20) NOT NULL,
  delivered_at timestamptz NOT NULL DEFAULT now(),
  detail text,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT lab_critical_alert_deliveries_channel_check
    CHECK (channel IN ('IN_APP', 'SMS', 'CALL_LOG')),
  CONSTRAINT lab_critical_alert_deliveries_status_check
    CHECK (status IN ('DELIVERED', 'LOGGED', 'PENDING', 'FAILED'))
);

CREATE INDEX IF NOT EXISTS ix_lab_critical_alert_deliveries_value
  ON ehospital.lab_critical_alert_deliveries (critical_value_id, delivered_at DESC);
CREATE INDEX IF NOT EXISTS ix_lab_critical_alert_deliveries_scope
  ON ehospital.lab_critical_alert_deliveries (hospital_id, branch_id, status);

-- In-app notifications for critical values, amended reports and published results.
CREATE TABLE IF NOT EXISTS ehospital.lab_notifications (
  notification_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hospital_id uuid NOT NULL REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  branch_id uuid NOT NULL REFERENCES ehospital.branches ON DELETE RESTRICT,
  recipient_user_id uuid NOT NULL REFERENCES ehospital.users ON DELETE RESTRICT,
  kind varchar(40) NOT NULL,
  entity_type varchar(40) NOT NULL,
  entity_id uuid NOT NULL,
  title varchar(200) NOT NULL,
  body text NOT NULL,
  acknowledged_by uuid REFERENCES ehospital.users ON DELETE RESTRICT,
  acknowledged_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT lab_notifications_kind_check
    CHECK (kind IN ('CRITICAL_VALUE', 'AMENDED_REPORT', 'RESULT_PUBLISHED')),
  CONSTRAINT lab_notifications_ack_check
    CHECK (acknowledged_at IS NULL OR acknowledged_by IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS ix_lab_notifications_recipient
  ON ehospital.lab_notifications (hospital_id, branch_id, recipient_user_id, acknowledged_at, created_at DESC);
