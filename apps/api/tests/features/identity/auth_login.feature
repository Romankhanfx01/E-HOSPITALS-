@AUTH-001 @AUTH-002 @AUTH-003 @AUTH-010 @security @phase-1
Feature: Staff login
  Staff authenticate with username or email and a password. Passwords are never stored
  or logged in plain text. Failed attempts are locked out and endpoints are rate limited.

  @AUTH-001
  Scenario: Valid credentials create an authenticated session
    Given an active staff user with a valid password
    When the user logs in with their username and password
    Then an access token and a refresh token are issued
    And the login event is audit-logged with time, IP and device

  @AUTH-003
  Scenario: Account is locked after five failed logins
    Given an active staff user with a valid password
    When the user enters a wrong password 5 times
    Then the account is locked
    And an audit entry records the lockout
    And the correct password no longer allows login until an administrator unlocks it

  @AUTH-002
  Scenario Outline: A password outside the policy is rejected
    When a user sets the password "<password>"
    Then the password is rejected
    And the reason states the policy rule

    Examples:
      | password   | reason                         |
      | short      | fewer than 10 characters       |
      | username   | equal to username              |
      | common123  | common or breached password    |

  @AUTH-010
  Scenario: Login is rate limited
    Given a client that has made many login attempts
    When another login request is submitted
    Then the request is rejected with the standard error envelope
