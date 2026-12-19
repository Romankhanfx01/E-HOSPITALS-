@REC-008 @phase-1
Feature: Patient timeline
  The patient timeline is derived from append-only audit events and never
  exposes PHI in its entries.

  Scenario: Timeline is derived from the audit trail
    Given an existing patient record
    When an authorized user changes the demographics
    Then the timeline lists the change without PHI
