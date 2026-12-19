@REC-006 @REC-008 @phase-1
Feature: Guardian and consent
  Minors require guardian details before registration, and consent flags are
  recorded with date and capturing user and audited (SRS §3.2.4).

  Scenario: Minor registration requires a guardian
    Given a patient whose estimated age indicates a minor
    When registration is saved without guardian details
    Then the save is rejected with a field-level reason

  Scenario: Consent flags are versioned with date and capturing user
    Given an existing patient record
    When treatment, SMS/WhatsApp and data-sharing consents are recorded
    Then each flag stores its value, date and capturing user
    And later changes are audit-logged
