@AUTH-001 @AUTH-004 @screen-AUTH-01 @phase-1
Feature: Login screen
  Staff log in and, where required, complete an MFA challenge. Navigation is built from
  the permission list returned by the server.

  Scenario: Login leads to a role-filtered shell
    Given a staff user with valid credentials
    When the user logs in through the login screen
    Then the application shell shows only modules permitted to that role
    And the user, role and department are visible in the top bar

  Scenario: Locked account shows a safe message
    Given an account locked after five failed logins
    When the user tries to log in again
    Then a plain-language lockout message is shown
    And no password hint is displayed
