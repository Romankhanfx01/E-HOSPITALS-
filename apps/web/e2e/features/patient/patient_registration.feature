@REC-001 @REC-002 @screen-REC-01 @phase-1
Feature: Patient search and registration screen
  Search is completed before a new patient is created. Potential matches require
  identity confirmation; loading, empty, error and permission states are present.

  Scenario: Duplicate warning appears before a new MRN is created
    Given an existing patient with the same CNIC
    When the receptionist searches and then starts a new registration
    Then potential matches are shown with minimum identifiers
    And the duplicate warning must be resolved before saving

  @journey @AUTH-001 @REC-001 @REC-002
  Scenario: Staff completes the Phase 1 registration journey through the timeline
    Given a staff user with valid credentials
    When the user logs in through the login screen
    And the receptionist opens the patient registry
    And the receptionist searches and then starts a new registration
    Then potential matches are shown with minimum identifiers
    When the receptionist confirms the possible match and saves
    Then the patient timeline is visible

  Scenario: Registration produces a patient card
    Given no duplicate match after search
    When the receptionist completes registration
    Then the generated MRN is displayed
    And a patient card with MRN barcode can be printed
