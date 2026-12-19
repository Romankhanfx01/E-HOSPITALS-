@AUTH-004 @security @phase-1
Feature: TOTP multi-factor authentication
  TOTP is mandatory for Super Admin and Hospital Admin, available to all staff, and
  mandatory for remote or VPN access.

  Scenario: Privileged user must complete TOTP
    Given a Super Admin with a valid password and enrolled TOTP
    When the user logs in with correct credentials
    Then a second TOTP challenge is required
    And no access token is issued before the code is verified

  Scenario: Invalid TOTP code is rejected
    Given a pending login for a privileged user
    When the user submits an incorrect TOTP code
    Then the login is rejected
    And the failed MFA attempt is audit-logged

  Scenario: Ordinary staff can use TOTP without being forced
    Given a staff user who is not Super Admin or Hospital Admin
    Then TOTP enrollment is available but not mandatory
