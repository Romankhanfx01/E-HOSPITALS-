# ADR-006 — Pharmacy purchase / GRN model

Status: **Accepted — human decision recorded 18 Dec 2026**. Owners: Solution Architect +
Pharmacy Manager (SRS §5.3, EHP-STACK-001 §13 finding 4). Raises: open-questions F-05.

## Context

The ERD contains `pharmacy_purchases` (owned by Pharmacy) and procurement
`goods_receipts` (owned by Inventory/Procurement). SAD §6 assigns medicine batches and
dispensing to Pharmacy, and POs/GRNs/stock ledger to Inventory. Phase 4 builds pharmacy
purchases; Phase 6 builds the full procurement flow. The starter SQL contains neither
table (finding F-04).

## Options

1. **One shared GRN table** owned by Inventory; Pharmacy calls a contract to record
   medicine receipts. Fewer tables, but creates cross-module write coupling and pulls
   Phase 6 ownership into Phase 4.
2. **Two models** — `pharmacy_purchases` in Pharmacy and `goods_receipts` in Inventory —
   each module owns and migrates its own table; a Phase 6 reconciliation report links
   both to the stock ledger.

## Decision

Option 2 — two models. It preserves module ownership (AGENTS.md §4.3) and phase order,
and the reconciliation requirement (XMOD-004) is satisfied by the ledger, not by a
shared table.

## Consequences

- Phase 4 migration creates `pharmacy_purchases`; Phase 6 creates `goods_receipts`.
- Both create `stock_transactions` entries through the owning module's contract.
- A Phase 6 reconciliation job proves every receipt has a ledger source.
- Phase 4 may now implement `pharmacy_purchases` under this decision.
