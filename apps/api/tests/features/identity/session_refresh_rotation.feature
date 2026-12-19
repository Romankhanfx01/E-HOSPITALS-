@AUTH-005 @AUTH-006 @security @phase-1
Feature: Session lifetime and refresh rotation
  Access tokens are short-lived; the refresh token rotates on every use with reuse
  detection. Sessions can be revoked server-side and have inactivity/absolute limits.

  Scenario: Refresh token rotates on use
    Given an authenticated session with refresh token R1
    When the client refreshes with R1
    Then a new access token and a new refresh token R2 are issued
    And R1 is no longer valid

  Scenario: Reuse of an old refresh token revokes the session family
    Given a refresh token R1 that has already been rotated to R2
    When a client presents R1 again
    Then the request is rejected
    And the whole session family is revoked and audit-logged

  Scenario: Logout invalidates the session server-side
    Given an authenticated user
    When the user logs out
    Then the access and refresh tokens cannot be used again
    And the session disappears from the active-session list

  @AUTH-005
  Scenario Outline: Session expires at the configured limit
    Given a session with the role "<role>"
    When the session is idle for "<idle>" minutes
    Then the session is expired

    Examples:
      | role     | idle |
      | doctor   | 31   |
      | cashier  | 31   |
      | admin    | 31   |
