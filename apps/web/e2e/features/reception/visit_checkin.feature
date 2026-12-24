@EHP-PHASE-001-2.1 @phase-2 @screen-REC-04
Feature: OPD visit check-in
  Reception registers an OPD visit and places the patient in the queue.

  @security
  Scenario: Reception can open the visit check-in screen
    Given a real reception user with valid credentials
    When the user opens the visit check-in screen
    Then the check-in form shows patient context and visit details
    And the form is accessible

  @security
  Scenario: Check-in rejects an invalid patient id
    Given a real reception user with valid credentials
    When the user opens the visit check-in screen
    And the user enters a non-uuid patient id
    And the user submits the check-in
    Then the screen shows a validation error
    And no visit is created