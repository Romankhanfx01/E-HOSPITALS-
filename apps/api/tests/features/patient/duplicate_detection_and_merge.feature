@REC-002 @REC-003 @REC-004 @phase-1
Feature: Duplicate detection and governed merge
  Duplicates are detected before registration and a duplicate never silently
  creates a second active MRN. Merges preserve the survivor and keep the old
  MRN searchable through a dual-permission, audited workflow.

  Scenario: Probable duplicate is rejected before a second MRN is issued
    Given an existing patient with the same CNIC and name
    When registration is attempted again
    Then a probable-duplicate conflict is raised
    And no second active MRN is created

  Scenario: Same CNIC cannot create a second active MRN without approval
    Given an existing active MRN for a CNIC
    When a second registration uses that CNIC
    Then the request is rejected with a duplicate conflict

  @audit
  Scenario: Merge preserves the survivor and keeps the old MRN searchable
    Given two patient records identified as duplicates
    When an authorized merge is approved
    Then the surviving MRN keeps the full history
    And the merged MRN redirects and remains searchable
    And the merge is audited
