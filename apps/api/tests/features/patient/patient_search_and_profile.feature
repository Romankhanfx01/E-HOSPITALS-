@REC-004 @phase-1
Feature: Patient search and profile
  Search returns only the minimum identifiers required at the front desk, and
  demographic corrections are audited without leaking PHI into the audit trail.

  Scenario: Search returns only minimum identifiers
    Given several patients with similar names
    When reception searches by name
    Then results show name, age, gender, father name and masked mobile digits

  Scenario: Demographic changes are audited without PHI
    Given an existing patient record
    When an authorized user changes the demographics
    Then an audit event records old and new values
    And identity-critical fields remain restricted
