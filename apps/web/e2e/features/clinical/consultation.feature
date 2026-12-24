@EHP-PHASE-001-2.1 @phase-2 @screen-OPD-01
Feature: OPD consultation draft and finalize
  Clinical staff open a consultation draft against an active visit and finalize it.

  @security
  Scenario: A doctor can open a consultation draft
    Given a real doctor user with valid credentials
    When the user opens the consultation screen for a valid visit
    Then the consultation draft form shows the visit context
    And the form is accessible

  @security
  Scenario: Finalize requires a created draft
    Given a real doctor user with valid credentials
    When the user opens the consultation screen without a draft
    Then the create action is disabled until a draft exists