@EHP-PHASE-001-2.1 @phase-2 @screen-REC-03
Feature: OPD appointment calendar
  Reception books appointments from server-provided doctor availability.

  @security
  Scenario: Reception can open the appointment calendar
    Given a staff user with valid credentials
    When the user opens the appointment calendar
    Then the calendar shows the selected branch context
    And appointment filters are available
