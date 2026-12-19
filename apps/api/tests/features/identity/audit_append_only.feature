@AUD-001 @AUD-002 @AUD-003 @AUD-004 @audit @security @phase-1
Feature: Immutable audit trail
  Every create, update, cancel, approve, export, login, permission change and sensitive
  read is recorded. The application role cannot alter audit entries.

  Scenario: A change writes an audit event with full provenance
    Given an authenticated user making an approved change
    When the change is saved
    Then an audit event records actor, role, timestamp, entity, before/after and correlation ID

  Scenario: The application role cannot update or delete audit logs
    Given the database role used by the API
    When it attempts UPDATE or DELETE on audit_logs
    Then the database rejects the statement

  Scenario: Audit search by user, patient, record type and date
    Given several recorded audit events
    When an authorized auditor filters by any supported dimension
    Then only matching events are returned

  Scenario: Break-glass and overrides are reported separately
    Given break-glass and allergy-override events in the period
    When the override report is run
    Then both appear with actor, reason and time
