@RBAC-003 @security @phase-1
Feature: Segregation of duties and patient scope
  Roles are personal, not shared. Doctors see full records only for patients under their
  care or referred to them. Break-glass is the reasoned exception.

  Scenario: Doctor accesses only an assigned or referred patient
    Given a doctor with no care relationship to a patient
    When the doctor requests the patient's full record
    Then the request is denied

  @safety
  Scenario: Break-glass access is reasoned, time-limited and reviewed
    Given an emergency affecting a patient outside the doctor's care
    When the doctor opens the record with a stated reason
    Then access is granted only for the limited window
    And the event is audit-logged and queued for review
    And no finance or user-management right is granted

  Scenario: Shared accounts are prohibited
    Given a named Super Admin account
    When a second workstation signs in with the same credentials
    Then a concurrent-session warning is raised
