@REC-007 @phase-1
Feature: Deceased status
  Recording a death marks the patient DECEASED, blocks future new care through
  the domain guard, and emits a versioned, PHI-free outbox event.

  Scenario: Recording death blocks new care
    Given an existing patient record
    When death is recorded with date and source
    Then the patient is marked deceased
    And new appointments or orders are blocked by the domain guard
    And a versioned PHI-free event is queued
