Feature: Consultation vertical slice
  @CLIN-001 @phase-2 @safety @audit
  Scenario: Doctor finalizes a consultation and later adds an immutable addendum
    Given a consultation exists in the doctor's branch
    When the doctor finalizes the consultation
    And the doctor records an addendum with a reason
    Then the original consultation remains final and the addendum is append-only

  @CLIN-002 @phase-2 @security
  Scenario: Cross-branch consultation is hidden
    Given a consultation belongs to another branch
    Then the consultation is not returned in the worklist
