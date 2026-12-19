@REC-001 @REC-005 @REC-008 @phase-1
Feature: Patient registration and MRN
  A unique, non-reused MRN is generated. Search shows only the minimum identifiers
  needed to disambiguate. Demographic edits are audited.

  # MRN format is TBD-06 — must be signed before test data is finalised.
  Scenario: New patient receives a unique non-reused MRN
    Given no existing patient matches the identity
    When the receptionist saves the registration
    Then a unique MRN is generated
    And the MRN cannot be reused

  Scenario: Search shows minimum disambiguating identifiers
    Given several patients with similar names
    When reception searches by name
    Then results show name, age, gender, father name and masked mobile digits

  Scenario: Demographic edit is audited with old and new values
    Given an existing patient record
    When an authorized user changes the demographics
    Then an audit event records old and new values
    And identity-critical fields remain restricted
