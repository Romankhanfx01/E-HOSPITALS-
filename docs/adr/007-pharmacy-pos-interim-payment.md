# ADR-007 — Pharmacy POS interim payment before Phase 6

Status: **Accepted — human decision recorded 18 Dec 2026**. Owners: Solution Architect +
Accounts Head. Raises: open-questions F-06; EHP-PHASE-001 §14.

## Context

Phase 4 delivers pharmacy POS sales (`pharmacy_sales`, `pharmacy_sale_items`) but billing
payments and cashier shifts only land in Phase 6. SRS PHAR-007 requires POS sales and
BILL-005 requires every cash collection to belong to an open cashier shift. The Phase
Plan explicitly defers this decision to a Phase 0 ADR.

## Options

1. **No money captured in Phase 4** — POS creates a sale with payment status `DEFERRED`,
   recorded through the `PaymentGate` default-allow adapter; all collection and shift
   reconciliation happens in Phase 6. Cleanest phase boundary, but Pharmacy UAT cannot
   demonstrate a complete cash sale.
2. **Minimal interim cash collection inside Pharmacy** — a tagged interim receipt
   sequence and amount, with `Idempotency-Key`, handed to Phase 6 for reconciliation and
   shift assignment. Demonstrable POS, but creates duplicate payment paths that Phase 6
   must retire.
3. **Pull billing payment tables into Phase 4** — rejected: violates phase order and
   module ownership (Billing owns payments).

## Decision

Option 2 — tagged interim receipts, with a hard rule: no invoice is posted and no
payment is written to Billing tables in Phase 4; interim receipts carry an
`interim_payment` marker and are reconciled into cashier shifts during Phase 6 (6.5).

## Consequences

- Phase 4 BDD feature `pharmacy_pos_sale` asserts the chosen flow explicitly.
- Phase 6 includes a migration/job to reconcile and disable the interim path.
- Phase 4 may now implement the tagged interim POS flow under this decision.
