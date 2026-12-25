# Phase 6 — Billing & Inventory SRS (BIL/INV-001…007)

**Status:** DRAFT — pending human owner approval (scope from EHP-PHASE-001 §10; TBD-11/12/13 open). No implementation authorized yet.
**Phase:** 6 (Billing & Inventory)
**SRS IDs:** FR-BIL-001…007, FR-INV-001…002 (proposed; align to SRS v4.0 during approval)
**Priority:** P1
**Evidence:** D (demo), C (claimed)

## Scope
Phase 6 turns every billable event from Phases 2–5 into a controlled, reconcilable financial record, and extends the minimal Phase 4 stock ledger into full inventory and procurement. It replaces the PaymentGate default-allow adapter with real cashier-shift capture and replays retained charge outbox rows.

## Requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-BIL-001 | Charge capture: consume billable events from Phases 2–5; backfill by replaying retained outbox rows; track unbilled source events | P1 |
| FR-BIL-002 | Invoices: invoices, invoice_items, price effective dating, basic panels/authorizations; consolidated vs department invoices (TBD-11); tax/FBR (TBD-13) | P1 |
| FR-BIL-003 | Payments & advances: payments, advances, split/partial, receipts, Idempotency-Key | P1 |
| FR-BIL-004 | Approvals: discounts, refunds, credit_notes via approval_requests maker-checker; approval limits (TBD-12); segregation of duties | P1 |
| FR-BIL-005 | Cashier shifts: open/close, expected vs actual by method, variance reason; replace PaymentGate default adapter; connect pharmacy POS payment | P1 |
| FR-INV-001 | Inventory & procurement: inventory_items, suppliers, purchase orders, goods receipts, stock issue, stock_counts, adjustments with approval | P1 |
| FR-BIL-006 | Reconciliation: jobs comparing payments to invoices and ledger to on-hand; exception queue | P1 |
| FR-BIL-007 | Billing screens follow one pattern: total, discount, amount paid, remaining balance, refund action (FR-SYS-008) | P1 |

## Non-Functional
- Hospital/branch tenancy, RBAC, auditability, optimistic locking, no hard deletes
- Synthetic data only; no live payment gateway (records remain auditable/PENDING where applicable)
- Outbox rows retained from Phases 2–5 are replayed in 6.1; no data loss
- Phase 4 `pharmacy_purchases` and Phase 6 `goods_receipts` remain separate GRN models (ADR-006); reconciliation bridges them
- Pharmacy POS payment wired in 6.5 per Phase 0 interim decision (ADR-007)

## Open TBDs (must be resolved or explicitly accepted before implementation)
- TBD-11: consolidated vs department invoices
- TBD-12: discount/refund approval limits
- TBD-13: tax/FBR handling
- TBD-06 (radiology partial refunds) remains deferred and is NOT in scope here

## Exit Gate
Finance UAT + reconciliation (per EHP-PHASE-001 §10).