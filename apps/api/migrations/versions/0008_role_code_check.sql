-- Role codes are loaded as RoleName value objects whose format is strictly
-- lowercase letters and underscores. Enforce that format at the database
-- boundary so legacy or raw-inserted reference data cannot make every affected
-- user's login fail while constructing roles.
ALTER TABLE ehospital.roles
  ADD CONSTRAINT ck_roles_code_format CHECK (code ~ '^[a-z_]+$');
