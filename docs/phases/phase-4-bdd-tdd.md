# Phase 4 — BDD and TDD Test Plan (Spec Draft)

**Status:** DRAFT — planned scenarios only. **No test has been written or executed for Phase 4.** Conventions follow `E-Hospital — QA, TDD and BDD Test Strategy (EHP-QA-001)` and existing `apps/api/tests/` + `apps/web/e2e/features/` patterns.

## Test layers and gates

| Layer | Scope | Gate |
|---|---|---|
| Unit (pytest) | Domain rules: FEFO ordering, expiry/quarantine filter, partial-fill arithmetic, running balance, alert thresholds | 100% of domain rules covered; mypy `--strict`, ruff, bandit clean |
| Integration (real PostgreSQL) | Row-locked deduction, no negative stock, transaction rollback, immutability triggers, tenancy/IDOR, audit chain, stock reconciliation | Rebuilt `ehospital_test` at Phase 4 head, synthetic seed only |
| API / RBAC matrix | Every `/api/v1/pharmacy/*` route mapped to server-side permission; anonymous 401, denial 403 + `access:denied` audit, cross-branch 404 | Matrix updated with Phase 4 rows, all green |
| Browser BDD + axe | PHR-01…05 screens with synthetic data; keyboard path and WCAG 2 A/AA | axe 0 violations; no fabricated clinical data |
| Pharmacy UAT + stock reconciliation | Named pharmacist/pharmacy manager executes UAT; ledger equals physical on-hand, signed | Human exit gate (EHP-PHASE-001 §8) |

All tests use **synthetic data only** on PostgreSQL. No live SMS/email/WhatsApp gateway: alert delivery asserts `PENDING`/in-app state, never claims a message was sent.

## Proposed BDD scenarios (Gherkin drafts)

```gherkin
@EHP-PHASE-001-4.1 @phase-4 @stock-ledger
Feature: Immutable medicine stock ledger
  Scenario: Deduction is row-locked and never produces negative stock
    Given a synthetic medicine with one active batch of 10 units in the actor's branch
    When two concurrent dispensings each request 7 units
    Then exactly one succeeds with 3 units remaining
    And the other returns CONFLICT with a correlation_id
    And every stock change has a linked immutable stock_transactions row

  Scenario: A ledger correction never overwrites history
    Given a posted stock transaction for a batch
    When an authorised user records a correction with a reason
    Then a linked reversal transaction is appended
    And the original row is unchanged
    And creator and approver are different users

@EHP-PHASE-001-4.2 @phase-4 @batch-fefo
Feature: Batch, expiry and low-stock alerts
  Scenario: FEFO selects the earliest non-expired batch by default
    Given two active batches of the same medicine expiring on different dates
    When the pharmacist dispenses the quantity
    Then the earliest-expiry batch is selected first
    And the dispensing record stores the chosen batch and FEFO rank

  Scenario: A reasoned FEFO override is audited
    Given an active batch with a later expiry
    When the pharmacist overrides FEFO with a non-blank reason
    Then the override reason is stored on the dispensing
    And an audit event is appended with the correlation_id

  Scenario: Expired or quarantined stock is unavailable
    Given a batch whose expiry date is in the past
    When the pharmacist attempts to dispense from that batch
    Then the request is rejected with VALIDATION_ERROR
    And the batch is marked quarantined

@EHP-PHASE-001-4.3 @phase-4 @screen-PHR-01 @screen-PHR-02
Feature: Safe partial dispensing
  Scenario: Allergy warning repeats at dispensing and requires a reason to override
    Given a finalized prescription for a patient with a recorded allergy
    When the pharmacist verifies the prescription
    Then the allergy warning is displayed
    And dispensing is blocked until a non-blank override reason is recorded
    And the override is audited

  Scenario: Partial dispensing tracks the remaining quantity and closes the prescription
    Given a finalized prescription item for 30 units
    When the pharmacist dispenses 12 units and then 18 units
    Then the remaining quantity is 18 and then 0
    And dispensing beyond the authorized quantity is rejected

  Scenario: Expired prescription cannot be dispensed
    Given a finalized prescription past its valid_until date
    When the pharmacist attempts dispensing
    Then the request is rejected until doctor revalidation

@EHP-PHASE-001-4.4 @phase-4 @screen-PHR-03
Feature: Pharmacy POS with interim tagged receipts (ADR-007)
  Scenario: A walk-in OTC sale creates a tagged interim receipt and no billing row
    Given an active OTC medicine in the actor's branch
    When the cashier submits a sale with an Idempotency-Key
    Then a pharmacy_sale with interim_payment marker is created
    And stock is deducted transactionally
    And no Billing invoice, payment, or cashier shift row is written

  Scenario: Prescription-only medicine is blocked without a valid prescription
    Given a medicine flagged prescription_only
    When the cashier submits a POS sale without a prescription reference
    Then the request is rejected with VALIDATION_ERROR
    And no stock is deducted

@EHP-PHASE-001-4.5 @phase-4 @screen-PHR-04
Feature: Sales returns quarantine
  Scenario: Returned medicine is quarantined before pharmacist resolution
    Given a completed pharmacy sale
    When the return is recorded
    Then the returned quantity enters quarantine stock
    And sellable on-hand is unchanged until pharmacist restock or write-off
    And the pharmacist decision and reason are recorded

@EHP-PHASE-001-4.6 @phase-4 @screen-PHR-05
Feature: Controlled-drug register
  Scenario: Controlled issue requires dual sign-off and keeps a running balance
    Given a controlled medicine with a verified running balance
    When an authorised pharmacist records an issue with patient/prescription reference
    Then the register row requires two distinct named signers
    And the running balance is updated and reconciled
    And a discrepancy raises an alert and audit event
```

## TDD test anchors (proposed)

| Area | Test file proposal | Key assertions |
|---|---|---|
| FEFO / expiry | `apps/api/tests/unit/pharmacy/test_fefo.py` | Order by expiry, expired/quarantine exclusion, empty-batch error |
| Partial dispensing | `apps/api/tests/unit/pharmacy/test_dispensing_rules.py` | Remaining arithmetic, close conditions, validity window |
| Stock ledger | `apps/api/tests/integration/test_pharmacy_stock_ledger.py` | `FOR UPDATE` concurrency, rollback, no negative stock, immutable rows, correction approval separation |
| Dispensing API | `apps/api/tests/api/test_pharmacy_dispensing_api.py` | Tenancy, RBAC, idempotency, audit chain, error envelope |
| POS & returns | `apps/api/tests/api/test_pharmacy_pos_returns.py` | ADR-007 marker/no billing rows, prescription-only block, quarantine-first return |
| Controlled drugs | `apps/api/tests/api/test_pharmacy_controlled_drugs.py` | Dual sign-off distinct users, running balance, discrepancy alert |
| RBAC matrix | `docs/security/rbac-matrix.csv` + executable test | All Phase 4 routes mapped; 401/403/404 negatives |
| Browser | `apps/web/e2e/features/pharmacy/*.feature` | PHR-01…05 journeys + axe WCAG 2 A/AA |
| Reconciliation | `scripts/` or pytest report | `SUM(stock_transactions.qty_in - qty_out) == batch.on_hand_qty` for every batch; signed by named human |

## Exit gate evidence required before Phase 4 closure

1. Full pytest suite green against PostgreSQL at Phase 4 Alembic head; RBAC matrix green; `mypy --strict`, ruff, bandit, OpenAPI consistency green.
2. Frontend typecheck, lint, vitest, build, and browser BDD + axe green (no stubbed claim of live pharmacy behaviour).
3. Live API probe covering positive and negative pharmacy paths with synthetic data.
4. Named human **Pharmacy UAT** and **signed stock reconciliation** (ledger equals on-hand) recorded in `docs/approvals/phase-4-approvals.md` (template to be created at implementation review).
