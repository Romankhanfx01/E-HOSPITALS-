-- Platform kernel: outbox envelope fields, idempotency, processed events, audit immutability.
ALTER TABLE ehospital.outbox_events
  ADD COLUMN actor varchar(160),
  ADD COLUMN hospital_id uuid REFERENCES ehospital.hospitals ON DELETE RESTRICT,
  ADD COLUMN branch_id uuid REFERENCES ehospital.branches ON DELETE RESTRICT,
  ADD COLUMN correlation_id uuid;

CREATE TABLE ehospital.processed_events (
  event_id uuid NOT NULL REFERENCES ehospital.outbox_events(event_id) ON DELETE RESTRICT,
  consumer varchar(120) NOT NULL,
  processed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (event_id, consumer)
);

CREATE TABLE ehospital.idempotency_keys (
  idempotency_key varchar(255) PRIMARY KEY,
  result_text text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION ehospital.forbid_audit_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_logs is append-only';
END; $$;

CREATE TRIGGER audit_logs_no_mutation
  BEFORE UPDATE OR DELETE ON ehospital.audit_logs
  FOR EACH ROW EXECUTE FUNCTION ehospital.forbid_audit_mutation();
