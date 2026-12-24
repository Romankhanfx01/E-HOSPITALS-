@EHP-PHASE-001-2.1 @phase-2 @screen-ADM-03 @screen-REC-03
Feature: OPD schedules and appointments
  Doctor availability and appointment booking are server-authoritative and branch-scoped.

  @security
  Scenario: A valid doctor schedule can be configured
    Given an administrator with schedule permission
    When a working session is saved for a doctor
    Then the schedule is available for appointment booking

  @security
  Scenario: Booking outside a schedule is rejected
    Given a doctor with no available session at the requested time
    When reception attempts to book an appointment
    Then the booking is rejected with a safe validation error

  @safety
  Scenario: A deceased patient cannot receive a new appointment
    Given a deceased patient
    When reception attempts to book an appointment
    Then the booking is rejected

  @audit
  Scenario: Cancellation preserves the appointment record
    Given a scheduled appointment
    When reception cancels the appointment with a reason
    Then the appointment remains recorded as cancelled
    And the action is audit logged
