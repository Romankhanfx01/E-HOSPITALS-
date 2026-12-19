@RBAC-001 @RBAC-002 @RBAC-004 @security @phase-1
Feature: Server-side permission checks
  Every screen, API endpoint, report and export enforces permissions server-side.
  Hiding a menu item is not a security control.

  Scenario: Authenticated user without the permission is denied and audited
    Given a staff user without the "patient:merge" permission
    When the user calls the merge endpoint directly
    Then the request is rejected with 403
    And the denied access is audit-logged

  Scenario: Direct API access is denied even if navigation is hidden
    Given a user whose role does not include an organization screen
    When the user calls that screen's API endpoint directly
    Then the request is rejected

  Scenario: Permission changes are versioned with old and new values
    Given an existing role-permission mapping
    When an administrator changes it
    Then who, when, old value and new value are recorded

  Scenario: Deactivating a user revokes sessions and tokens immediately
    Given an active user with a live session
    When an administrator deactivates the user
    Then the session and API tokens are rejected on the next request
