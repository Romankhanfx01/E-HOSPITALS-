@REC-001 @REC-002 @screen-REC-01 @phase-1
Feature: Patient search and registration screen
  Search is completed before a new patient is created. Potential matches require
  identity confirmation; loading, empty, error and permission states are present.

  Scenario: Duplicate warning appears before a new MRN is created
    Given an existing patient with the same CNIC
    When the receptionist searches and then starts a new registration
    Then potential matches are shown with minimum identifiers
    And the duplicate warning must be resolved before saving

  Scenario: Registration produces a patient card
    Given no duplicate match after search
    When the receptionist completes registration
    Then the generated MRN is displayed
    And a patient card with MRN barcode can be printed
