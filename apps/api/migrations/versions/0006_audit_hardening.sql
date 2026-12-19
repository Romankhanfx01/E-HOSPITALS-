-- AUD-002: append-only audit log with hash-chained tamper evidence.
-- 0002 already blocks UPDATE/DELETE; this revision adds TRUNCATE protection and
-- links every row to its predecessor so any offline edit is detectable.
--
-- The hash is computed in the database (not by the application), so a caller
-- cannot forge a chain. An advisory transaction lock serialises concurrent
-- inserts to keep the chain unambiguous.

-- 1. Chain columns (nullable for the harmless case of a pre-existing DB).
ALTER TABLE ehospital.audit_logs
  ADD COLUMN IF NOT EXISTS prev_hash varchar(64),
  ADD COLUMN IF NOT EXISTS row_hash varchar(64);

-- 2. Stable canonical payload. occurred_at is normalised to UTC so a timezone
--    change of the stored value is also detected by verification.
CREATE OR REPLACE FUNCTION ehospital.audit_canonical_payload(
  p_prev varchar, p_action varchar, p_entity_type varchar, p_entity_id uuid,
  p_actor uuid, p_hospital uuid, p_branch uuid, p_correlation uuid,
  p_reason text, p_before jsonb, p_after jsonb, p_occurred timestamptz
) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT coalesce(p_prev, '') || '|' || coalesce(p_action, '') || '|' ||
         coalesce(p_entity_type, '') || '|' || coalesce(p_entity_id::text, '') || '|' ||
         coalesce(p_actor::text, '') || '|' || coalesce(p_hospital::text, '') || '|' ||
         coalesce(p_branch::text, '') || '|' || coalesce(p_correlation::text, '') || '|' ||
         coalesce(p_reason, '') || '|' || coalesce(p_before::text, '') || '|' ||
         coalesce(p_after::text, '') || '|' ||
         to_char(p_occurred AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US')
$$;

-- 3. BEFORE INSERT: bind the new row to the current chain head.
CREATE OR REPLACE FUNCTION ehospital.audit_chain_insert() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_last varchar(64);
BEGIN
  PERFORM pg_advisory_xact_lock(hashtext('ehospital.audit_logs.chain')::bigint);
  SELECT row_hash INTO v_last
  FROM ehospital.audit_logs
  ORDER BY audit_id DESC
  LIMIT 1;
  NEW.prev_hash := coalesce(v_last, repeat('0', 64));
  NEW.row_hash := encode(
    digest(
      ehospital.audit_canonical_payload(
        NEW.prev_hash, NEW.action, NEW.entity_type, NEW.entity_id,
        NEW.actor_user_id, NEW.hospital_id, NEW.branch_id, NEW.correlation_id,
        NEW.reason, NEW.before_data, NEW.after_data, NEW.occurred_at),
      'sha256'),
    'hex');
  RETURN NEW;
END; $$;

CREATE TRIGGER audit_logs_chain_insert
  BEFORE INSERT ON ehospital.audit_logs
  FOR EACH ROW EXECUTE FUNCTION ehospital.audit_chain_insert();

-- 4. TRUNCATE is a statement-level operation; the 0002 row trigger cannot see it.
CREATE OR REPLACE FUNCTION ehospital.forbid_audit_truncate() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_logs is append-only: TRUNCATE is forbidden';
END; $$;

CREATE TRIGGER audit_logs_no_truncate
  BEFORE TRUNCATE ON ehospital.audit_logs
  FOR EACH STATEMENT EXECUTE FUNCTION ehospital.forbid_audit_truncate();

-- 5. Whole-chain verification used by integration tests and audit exports.
CREATE OR REPLACE FUNCTION ehospital.verify_audit_chain() RETURNS boolean
LANGUAGE plpgsql AS $$
DECLARE
  rec record;
  v_expected varchar(64);
  v_prev varchar(64) := repeat('0', 64);
  v_payload text;
BEGIN
  FOR rec IN SELECT * FROM ehospital.audit_logs ORDER BY audit_id LOOP
    v_payload := ehospital.audit_canonical_payload(
      v_prev, rec.action, rec.entity_type, rec.entity_id,
      rec.actor_user_id, rec.hospital_id, rec.branch_id, rec.correlation_id,
      rec.reason, rec.before_data, rec.after_data, rec.occurred_at);
    v_expected := encode(digest(v_payload, 'sha256'), 'hex');
    IF rec.prev_hash IS DISTINCT FROM v_prev
       OR rec.row_hash IS DISTINCT FROM v_expected THEN
      RETURN false;
    END IF;
    v_prev := rec.row_hash;
  END LOOP;
  RETURN true;
END; $$;

-- 6. Backfill rows created before this revision (a no-op on a fresh database).
--    The append-only UPDATE guard is lifted only for this one migration step.
DO $$
DECLARE
  rec record;
  v_expected varchar(64);
  v_prev varchar(64) := repeat('0', 64);
  v_payload text;
BEGIN
  IF EXISTS (SELECT 1 FROM ehospital.audit_logs WHERE row_hash IS NULL) THEN
    ALTER TABLE ehospital.audit_logs DISABLE TRIGGER audit_logs_no_mutation;
    FOR rec IN SELECT * FROM ehospital.audit_logs ORDER BY audit_id LOOP
      v_payload := ehospital.audit_canonical_payload(
        v_prev, rec.action, rec.entity_type, rec.entity_id,
        rec.actor_user_id, rec.hospital_id, rec.branch_id, rec.correlation_id,
        rec.reason, rec.before_data, rec.after_data, rec.occurred_at);
      v_expected := encode(digest(v_payload, 'sha256'), 'hex');
      UPDATE ehospital.audit_logs
         SET prev_hash = v_prev, row_hash = v_expected
       WHERE audit_id = rec.audit_id;
      v_prev := v_expected;
    END LOOP;
    ALTER TABLE ehospital.audit_logs ENABLE TRIGGER audit_logs_no_mutation;
  END IF;
END $$;
