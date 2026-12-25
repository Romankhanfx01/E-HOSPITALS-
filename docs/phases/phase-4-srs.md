# Phase 4 — Pharmacy SRS Requirement Baseline (Spec Draft)

**Status:** DRAFT — extracted from `E-Hospital-SRS-v4.0-Enterprise-Expansion.docx` (PRD mirror `E-Hospital-PRD-v1.0-Aligned-with-SRS-v4.0.docx`) and `E-Hospital — Phased Delivery Plan (EHP-PHASE-001 v1.0).docx`. No acceptance criteria are marked passed; nothing is implemented.

## Priority and traceability IDs

- SRS release-1 must/should requirements: `PHAR-001…PHAR-012` (10 Must, 2 Should).
- Phase plan screens: `PHR-01…PHR-05` (UI/UX spec §screen list).
- Existing traceability rows: `docs/traceability/matrix.csv` `PHAR-001…012` (provisional, `NOT STARTED`). Rows stay `NOT STARTED` until code and tests land.

## Functional requirements

| ID | Priority | Requirement (source wording, condensed) | Acceptance criteria (proposed, to be human-confirmed) | Slice |
|---|---|---|---|---|
| PHAR-001 | Must | Manage medicine catalog with generic/brand, strength, form, unit hierarchy, storage class. | Existing `medicines` extended by `medicine_units`, `storage_class`, `controlled` flag; versioned/deactivatable; authoritative data, no free-text pricing. | 4.2 |
| PHAR-002 | Must | Batch stock with expiry; dispensing selects earliest-expiry batch first (FEFO); expired stock blocked and quarantined. | `medicine_batches` carries `expiry_date`, `on_hand_qty`, `quarantine_reason`; FEFO selects non-expired, non-quarantined batches by `(expiry_date, batch_id)`; expired batch cannot be dispensed. | 4.1, 4.2 |
| PHAR-003 | Must | Pharmacist verifies prescription before dispensing; allergy/dose warnings repeat at dispensing; override requires reason. | Verification records `verified_by`/`verified_at`; local allergy and duplicate-therapy checks reuse the Phase 2 rules; override stores non-blank reason and writes hash-chained audit event. | 4.3 |
| PHAR-004 | Must | Partial dispensing; remaining quantity tracked against prescription; closes when fully dispensed or expired. | `dispensing_items` sum per `prescription_item_id` ≤ authorized quantity; remaining = authorized − dispensed; status transitions `PARTIAL`/`DISPENSED`/`EXPIRED`; row lock prevents over-dispense under concurrency. | 4.3 |
| PHAR-005 | Must | Generic substitution only per hospital policy and patient/doctor consent rule (TBD-10); substitution recorded on dispensing record. | **Gated by open TBD-10**: default `substitution_enabled = false`; no substitution path is exposed until policy and consent rules are decided and recorded. | 4.3 (blocked) |
| PHAR-006 | Must | Stock deduction is transactional with the sale; dispensing beyond available batch stock is impossible. | Deduction and dispensing/sale in one DB transaction; `SELECT ... FOR UPDATE` on batch row; check `on_hand_qty >= qty`; no negative stock; compensating correction uses linked reversal transaction, never direct overwrite. | 4.1, 4.3, 4.4 |
| PHAR-007 | Must | POS sale for walk-in/OTC items per policy; prescription-only medicines blocked for POS without prescription. | `pharmacy_sales`/`pharmacy_sale_items`; `interim_payment` tagged receipt per ADR-007; `prescription_only` medicine rejected without linked valid prescription; idempotency key on submit. | 4.4 |
| PHAR-008 | Must | Sales returns go to quarantine, never directly to sellable stock; pharmacist decision (restock if sealed/valid, else write-off) recorded. | `sales_returns` creates a quarantine batch movement first; restock/write-off requires pharmacist identity, reason, and linked `stock_transactions` row. | 4.5 |
| PHAR-009 | Must | Low-stock and near-expiry alerts with configurable thresholds; reorder suggestion from minimum level and recent consumption. | Config-driven thresholds per hospital/branch; alert rows or in-app queue (no live SMS/email assumed); `PENDING` delivery status where external channel is absent. | 4.2 |
| PHAR-010 | Must | Controlled/narcotic medicines: separate register, every receipt/issue with patient/prescription reference, running balance, dual sign-off, discrepancy alert. | `controlled_drug_register` append-only; every movement references source doc and patient/prescription; running balance verified; two distinct named users sign off; discrepancy raises alert and audit event. | 4.6 |
| PHAR-011 | Should | Medicine labels printed with patient name, medicine, dose instructions (English/Urdu), expiry. | Printable label preview shows all four fields; English/Urdu rendering checked manually in UAT; no fabricated translation. | 4.4 |
| PHAR-012 | Must | Purchase orders, GRN, supplier management, purchase returns, supplier payment tracking (basic). | Phase 4 implements `pharmacy_purchases` (GRN source header) and batch receipt per ADR-006; full PO/procurement/supplier payment lands in Phase 6 (`purchase_orders`, `goods_receipts`, `suppliers`); interim scope explicitly disclosed. | 4.2 (partial) |

## Screen baseline (EHP-UI-UX-001 / EHP-PHASE-001 §8)

| Screen | User | Required interaction rule |
|---|---|---|
| PHR-01 Pharmacy dispensing queue | Pharmacist | Patient/MRN banner, allergy alert, prescription validation, availability, partial-fill status |
| PHR-02 Batch/FEFO selection | Pharmacist | Batch, expiry, available qty, FEFO default, override reason; expired/quarantined unavailable; over-dispense blocked |
| PHR-03 Pharmacy POS | Cashier/Pharmacist | Item scan/search, qty, batch, ADR-007 tagged interim receipt, receipt/label preview |
| PHR-04 Purchases, GRN & returns | Pharmacy Manager | Receipt/batch/expiry, return quarantine, stock ledger view |
| PHR-05 Controlled-drug register | Authorized pharmacist/manager | Running balance, patient/prescription link, dual signature, discrepancy |

## Explicit out of scope for Phase 4

- Billing invoices, payments, cashier shifts, GL posting (Phase 6; ADR-007).
- Full procurement: `suppliers`, `purchase_orders`, `goods_receipts`, three-way match (Phase 6; ADR-006).
- Generic substitution execution (blocked on TBD-10).
- Inter-branch stock transfers and stock valuation policy (Phase 6+).
- Live SMS/email/WhatsApp delivery; alerts are in-app with `PENDING` external delivery status.
- Prescription-to-sale automatic flow across modules (`TBD-07` in SRS-derived reference; no unapproved assumptions).
- Hard delete of any clinical, financial, or stock record.
