-- Role codes are loaded as RoleName value objects whose format is strictly
-- lowercase letters and underscores. Fail before DDL with an actionable error
-- if a pre-0008 database contains legacy/raw invalid reference data; silently
-- normalizing role codes could change authorization semantics.
DO $$
DECLARE
  invalid_count integer;
BEGIN
  SELECT count(*)
    INTO invalid_count
    FROM ehospital.roles
   WHERE code !~ '^[a-z_]+$';

  IF invalid_count > 0 THEN
    RAISE EXCEPTION
      '0008 cannot be applied: ehospital.roles contains % invalid role code(s); review and normalize codes to lowercase letters/underscores, then retry the migration',
      invalid_count
      USING ERRCODE = 'check_violation';
  END IF;
END
$$;

ALTER TABLE ehospital.roles
  ADD CONSTRAINT ck_roles_code_format CHECK (code ~ '^[a-z_]+$');
