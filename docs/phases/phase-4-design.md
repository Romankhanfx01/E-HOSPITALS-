# Phase 4 — Pharmacy Architecture and Data Design (Spec Draft)

**Status:** DRAFT — design proposal for human review. No migration, module, route, or permission has been created. Based on `E-Hospital-SAD-v1.0`, `E-Hospital-ERD-Data-Model-v1.0`, `E-Hospital-PostgreSQL-Database-Schema-v1.0.sql`, `E-Hospital-UI-UX-Specification-v1.0`, ADR-006, ADR-007, and current `main` (`2c0480a`, Alembic head `0025`).

## 1. Module ownership (SAD §6, ERD §4)

| Module | Owns in Phase 4 | Does not own |
|---|---|---|
| `pharmacy` (new, under `apps/api/src/ehospital/modules/pharmacy/`) | `medicines` extension, `medicine_units`, `medicine_batches`, `pharmacy_purchases`, `dispensings`, `dispensing_items`, `pharmacy_sales`, `pharmacy_sale_items`, `sales_returns`, `controlled_drug_register`, `stock_transactions` contract owner for medicines | Billing invoices, payments, cashier shifts, `goods_receipts`, `purchase_orders`, `suppliers`, `stock_counts` |
| `clinical` (existing, Phase 2.5) | Finalized prescriptions and items (immutable via `0013` triggers) | Dispensing quantities and batch selection |
| `inventory` / `billing` (Phase 6) | Full procurement, stock ledger extension, payments and shifts | Phase 4 medicine batch movements |

Contract boundary: `inventory.contracts.StockLedger` (minimal) is implemented by Pharmacy for medicine batches in Phase 4; Phase 6 extends it to general inventory without rewriting Phase 4 ledger rows. Every stock change references an authorized source document and creates an immutable `stock_transactions` row (PRD XMOD-004). Corrections are linked reversals with approval and reason — no direct update or delete.

## 2. Proposed migrations (numbering provisional, from head `0025`)

| Revision | Slice | Tables / changes | Reversibility |
|---|---|---|---|
| `0026_phase4_stock_ledger` | 4.1 | `medicine_units`, `medicine_batches` (extend/extant catalogue), `stock_transactions` (medicine-scoped), stock ledger helpers/triggers | Explicit downgrade drops Phase 4-only objects; no destructive change to `0012`/`0013` |
| `0027_phase4_purchases_batches` | 4.2 | `pharmacy_purchases`, `pharmacy_purchase_items`, expiry/quarantine columns, alert configuration | Additive; reversible |
| `0028_phase4_dispensing` | 4.3 | `dispensings`, `dispensing_items`, partial-fill counters and immutability guards | Additive; reversible |
| `0029_phase4_pos_returns` | 4.4, 4.5 | `pharmacy_sales`, `pharmacy_sale_items`, `sales_returns`, quarantine movement support, idempotency keys | Additive; reversible |
| `0030_phase4_controlled_drugs` | 4.6 | `controlled_drug_register`, dual-signature columns, discrepancy alert flags | Additive; reversible |
| `0031_phase4_permissions` | all | Pharmacy permission rows + RBAC matrix entries | Reversible DELETE of inserted permissions only |

All tables carry `hospital_id`, `branch_id`, `created_at`/`created_by`, `updated_at`/`updated_by`, and deactivation/quarantine state where applicable (SRS §3.5.1). Foreign keys use `ON DELETE RESTRICT`. Check constraints forbid negative `on_hand_qty` and invalid status values. `medicines` (existing `0012`) gains `unit_id`/`storage_class`/`prescription_only`/`controlled` via additive `ALTER TABLE`, never by rewriting history.

## 3. Data invariants (must be enforced in DB + application)

1. **FEFO default:** among non-expired, non-quarantined batches of the same medicine and branch, select `ORDER BY expiry_date ASC, batch_id ASC`; any override of FEFO requires a non-blank reason and audit event.
2. **No over-dispense:** `SELECT ... FOR UPDATE` on `medicine_batches`; `on_hand_qty >= requested_qty`; `SUM(dispensing_items.quantity)` per `prescription_item_id` ≤ authorized quantity from finalized `prescription_items`.
3. **Transactional stock deduction:** dispensing/sale and `stock_transactions` insert commit in the same DB transaction; a failed sale leaves no stock movement.
4. **Expired / quarantined stock unavailable:** `expiry_date >= CURRENT_DATE` and `quarantine_status IS NULL`; expired batches are quarantined and excluded from FEFO.
5. **Returns quarantine first:** `sales_returns` movement lands in quarantine; restock or write-off is a separate pharmacist decision with reason and linked ledger reversal.
6. **Controlled drugs:** separate append-only register; each row references receipt/issue source, patient/prescription reference, running balance, and two distinct named sign-off users (`signer_one_id <> signer_two_id`); discrepancy raises alert + audit event.
7. **Immutability:** `stock_transactions`, `dispensings`, `dispensing_items`, `pharmacy_sales`, `pharmacy_sale_items`, `controlled_drug_register` have no application hard-delete path; DB triggers reject UPDATE/DELETE on posted ledger rows.
8. **Tenancy and audit:** all reads/writes scoped by `hospital_id` and actor `branch_id`; cross-branch IDs return `NOT_FOUND`; mutating routes append hash-chained `AuditEvent` rows with `get_correlation_id()`; errors use `{code,message,correlation_id}`.

## 4. Proposed API surface (`/api/v1/pharmacy/*`)

Routes are a design proposal only; exact verbs and schemas freeze at implementation review.

| Area | Proposed routes | Permission codes |
|---|---|---|
| Catalogue extension | `GET /medicines`, `PATCH /medicines/{id}`, `GET/POST /medicine-units` | `medicine:read`, `medicine:manage` (existing) |
| Stock & batches | `GET /stock`, `GET /batches`, `POST /batches/quarantine`, `GET /stock/transactions`, `POST /stock/corrections` | `pharmacy:stock_read`, `pharmacy:stock_manage`, `pharmacy:stock_approve` (correction creator ≠ approver per PRD 248) |
| Purchases / GRN | `POST /purchases`, `GET /purchases`, `POST /purchases/{id}/receive` | `pharmacy:purchase_read`, `pharmacy:purchase_manage` |
| Dispensing | `GET /dispensings/queue`, `POST /dispensings`, `GET /dispensings/{id}` | `pharmacy:dispense_read`, `pharmacy:dispense_manage`, `pharmacy:dispense_verify` |
| POS (ADR-007) | `POST /sales`, `GET /sales`, `GET /sales/{id}/receipt`, `GET /sales/{id}/labels` | `pharmacy:sale_read`, `pharmacy:sale_manage` |
| Returns | `POST /returns`, `GET /returns`, `POST /returns/{id}/resolve` | `pharmacy:return_read`, `pharmacy:return_manage` |
| Controlled drugs | `GET /controlled-drug-register`, `POST /controlled-drug-register/entries`, `POST /controlled-drug-register/{id}/dual-sign` | `pharmacy:controlled_read`, `pharmacy:controlled_manage`, `pharmacy:controlled_approve` |
| Alerts | `GET /alerts` (low-stock, near-expiry, discrepancy) | `pharmacy:alert_read` |

ADR-007 rule for `POST /sales`: sale carries `interim_payment` marker and amount, `Idempotency-Key` required; **no Billing invoice or payment row is written**; Phase 6 reconciles tagged receipts into cashier shifts.

ADR-006 rule for `POST /purchases`: creates `pharmacy_purchases` + batch receipt + `stock_transactions`; Phase 6 `goods_receipts` reconciles to the same ledger.

## 5. UI/UX notes (EHP-UI-UX-001 §5.5, screens PHR-01…05)

- Persistent patient/MRN banner at verification, dispensing, and POS handoff.
- Dispensing queue shows allergy alert, prescribed/dispensed/remaining quantities, FEFO batch selector with expiry and available qty, substitution reason (disabled until TBD-10), and controlled-drug dual-sign panel.
- Barcode scanners behave as keyboard input; full keyboard path and axe WCAG 2 A/AA check required.
- Light/dark/system theme toggle and existing design tokens (`apps/web/src/shared/design/tokens.css`) apply unchanged.
- Labels include patient name, medicine, dose instructions (English/Urdu), expiry — Urdu text rendering verified in UAT, not generated by AI.

## 6. Open decision gate

**TBD-10 generic substitution** is open (`docs/open-questions.md`, `docs/phases/phase-4-tbd10-decision-pack.md`). Until a named Medical Director + Pharmacy Manager decision is recorded, PHAR-005 substitution execution is disabled and no substitution consent UI is offered.
