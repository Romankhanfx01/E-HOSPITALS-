@REC-002 @safety @phase-1
Feature: Temporary unknown patient for emergency care
  Emergency care can start with a temporary identity; no clinical or billing record is
  lost when the real identity is established.

  Scenario: Temporary identity is created without delaying care
    Given an emergency patient whose identity is unknown
    When reception creates a temporary record with estimated age and gender
    Then the record is usable for clinical and billing events
    And it carries a temporary identifier and distinguishing notes

  Scenario: No record is lost when the temporary record is merged
    Given a temporary patient with consultations and charges
    When identity is established and the record is merged under REC-004
    Then all clinical and billing records remain linked to the surviving MRN
