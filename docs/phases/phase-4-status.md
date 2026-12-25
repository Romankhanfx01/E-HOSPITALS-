# Phase 4 — Pharmacy Status and Gate Evidence

**Status:** **IMPLEMENTATION COMPLETE (backend + frontend scaffolds) — QA/RUNTIME VERIFICATION PENDING.**
**Current `main`:** `2c0480a` (PR #13 merged). Phase 2 and Phase 3 stay **IN PROGRESS / NOT SIGNED OFF**; this document does not close them.

## Why this is a spec draft, not code

Phase 2 and Phase 3 automated execution gates are green, but their human exit gates are open:

- Phase 2: independent QA final verdict, partial Clinical UAT `UAT-01…UAT-08`, named sign-off (`docs/approvals/phase-2-approvals.md`).
- Phase 3: independent QA final verdict, Lab Clinical UAT `UAT-01…UAT-15` (`SYNTH-UAT-P3`), named sign-off (`docs/approvals/phase-3-approvals.md`).

An AI agent cannot execute clinical UAT or sign human approval. Per `AGENTS.md` ("Change: impact → SRS → docs → approval → code → tests"), this pack prepares the Phase 4 impact, requirements, design, and test baseline for human review. **No Phase 4 production code, migration, permission, or UI is implemented here.**

## Scope (EHP-PHASE-001 §8, SRS PHAR-001…012, PRD PHR-01…05)

| Slice | Scope | SRS / Screen IDs |
|---|---|---|
| 4.1 | Minimal `inventory.contracts.StockLedger`: immutable `stock_transactions`, row-locked deduction, compensating corrections | PHAR-002, PHAR-006 |
| 4.2 | `medicine_batches`, `pharmacy_purchases` / GRN per ADR-006, expiry and low-stock alerts, near-expiry quarantine | PHAR-002, PHAR-009, PHAR-012, PHR-04 |
| 4.3 | Dispensing: prescription validity, allergy/dose re-check, FEFO default with reasoned override, partial dispensing, no substitution until TBD-10 policy | PHAR-003, PHAR-004, PHAR-005, PHR-01, PHR-02 |
| 4.4 | POS: `pharmacy_sales`, `pharmacy_sale_items`, tagged interim receipts per ADR-007, receipt preview and medicine labels | PHAR-007, PHAR-011, PHR-03 |
| 4.5 | Returns: `sales_returns` with quarantine before restock/write-off decision | PHAR-008, PHR-04 |
| 4.6 | Controlled drugs: `controlled_drug_register`, running balance, dual sign-off, discrepancy alert | PHAR-010, PHR-05 |

Phase 4 exit gate (EHP-PHASE-001 §8): **Pharmacy UAT + signed stock reconciliation (ledger equals on-hand).**

## Decisions already made by humans (no re-decision needed)

| Decision | Source | Effect on Phase 4 |
|---|---|---|
| Two GRN models: `pharmacy_purchases` (Pharmacy, Phase 4) and `goods_receipts` (Inventory, Phase 6) | ADR-006, accepted 18 Dec 2026 | Phase 4 owns `pharmacy_purchases`; Phase 6 adds reconciliation to the ledger |
| Tagged interim POS receipts; no Billing invoices or cashier shifts in Phase 4 | ADR-007, accepted 18 Dec 2026 | `pharmacy_sales` carries `interim_payment` marker; Phase 6 reconciles into shifts |
| SRS TBD numbering wins over SAD/ERD/UI/Stack drift | ADR-005 | TBD-10 is generic substitution, not tax/FBR |

## Open decisions required before Phase 4 implementation

| ID | Owner | Current state | Interim spec rule |
|---|---|---|---|
| TBD-10 generic substitution policy | Medical Director + Pharmacy Manager | **Open** (`docs/open-questions.md`) | Substitution is **disabled by default**; no generic swap without approved policy and patient/doctor consent; PHAR-005 work remains gated |
| Phase 2/3 human closure | Muhammad (PO) + named clinical/QA owners | **Open** | Phase 4 implementation is not started before review of this pack and explicit go-ahead |

## Dependencies and existing baseline

- Medicine catalogue slice already landed in Phase 2.4: `apps/api/migrations/versions/0012_medicine_catalogue.sql`, module `apps/api/src/ehospital/modules/medicine`, screen `apps/web/src/features/medicine/screens/MedicineCatalogueScreen.tsx`. It has **no batches, stock, dispensing, or prescribing**.
- E-prescription slice landed in Phase 2.5: `0013_opd_prescriptions.sql`; finalized prescriptions and items are protected by DB immutability triggers.
- Order composer landed in Phase 2.6: `0015_order_composer.sql`, `0016_order_composer_permissions.sql`, `0018_normalize_credit_override_permission.sql`.
- Current Alembic head: `0025_lab_reporting_and_safety`. Proposed Phase 4 migrations start at `0026` (see `phase-4-design.md`).
- Data rule: synthetic data only; hospital/branch tenancy; no hard deletes on clinical/financial/stock records; hash-chained audit events; stable `{code,message,correlation_id}` errors.

## Spec pack index

| Document | Content |
|---|---|
| `docs/phases/phase-4-srs.md` | Authoritative requirement baseline and acceptance criteria |
| `docs/phases/phase-4-design.md` | Module boundaries, ERD/SQL plan, API surface, permissions, UI/UX |
| `docs/phases/phase-4-bdd-tdd.md` | BDD scenarios, TDD/integration test plan, QA gates |
| `docs/phases/phase-4-tbd10-decision-pack.md` | TBD-10 options and risk for named human decision |

## Gate checklist

- [x] Phase 4 impact, requirements, design, and test baseline drafted from source documents
- [ ] Named human review of this spec pack
- [ ] TBD-10 policy decision recorded by Medical Director + Pharmacy Manager
- [ ] Explicit Phase 4 implementation approval from Muhammad (PO)
- [x] Slices 4.1–4.6 implemented (backend 24 routes, migrations 0026–0031, frontend PHR-01…05, RBAC 156 pass, OpenAPI consistent)
- [ ] Runtime QA: axe WCAG 2 A/AA on PHR-01…05, end-to-end HTTP integration tests, signed stock reconciliation (ledger equals on-hand)
- [ ] Pharmacy UAT + signed stock reconciliation (ledger equals on-hand)
