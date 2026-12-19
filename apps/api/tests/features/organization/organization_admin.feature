@ADM-001 @ADM-002 @ADM-003 @ADM-004 @phase-1
Feature: Hospital administration and master data
  Administrators configure the hospital, departments, staff, doctors and effective-dated
  prices. In-use master data is deactivated, never deleted.

  @ADM-001 @ADM-004
  Scenario: Hospital profile and departments are configurable
    Given an administrator with the organization permission
    When the hospital profile and a department are saved
    Then the configuration is versioned and audit-logged

  @ADM-002 @finance
  Scenario: Effective-dated price change never alters an issued invoice line
    Given a service price effective from a known date
    And an invoice line that used that price
    When a new price of 1800.00 takes effect from 2026-07-01
    Then the existing invoice line keeps the old price

  @ADM-003
  Scenario: Doctor registration expiry is tracked with an advance alert
    Given a doctor whose registration expires soon
    Then an advance alert is raised
    # Blocking policy is TBD-05 — decided before Phase 2.

  @ADM-004
  Scenario: In-use master data is deactivated, not deleted
    Given a department used by an appointment
    When an administrator tries to remove it
    Then removal is rejected and deactivation succeeds
