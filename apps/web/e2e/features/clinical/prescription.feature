@EHP-PHASE-001-2.1 @phase-2 @screen-OPD-02
Feature: OPD prescription composer and finalize
  A prescriber composes a prescription against an active consultation; safety checks run on finalize.

  @security
  Scenario: A prescriber can open a prescription composer
    Given a real doctor user with valid credentials
    When the user opens the prescription screen for a valid consultation
    Then the prescription composer shows the consultation context
    And the form is accessible

  @security
  Scenario: Submitting requires valid patient and prescriber ids
    Given a real doctor user with valid credentials
    When the user opens the prescription screen with invalid ids
    Then the screen shows a validation error
    And no prescription is created