# Open Questions and Decision Register

Rules (AGENTS.md §1): the higher-ranked document wins; where a safe default is needed,
patient safety > data integrity > security > financial control > convenience.
Record the decision in `docs/adr/`, name the owner from the SRS TBD log, and report it.
No module enters development with an unresolved TBD that affects it.

## A. Baseline TBD log — SRS §5.3 (authoritative numbering)

| ID | Decision needed | Owner | Needed before | Status | Safe default / note |
| --- | --- | --- | --- | --- | --- |
| TBD-01 | Cloud vs on-premise deployment; RPO/RTO validation | Hospital Admin + IT | Phase 1 | **Resolved 18 Dec 2026** | On-premise: Compose + MinIO on hospital LAN, VPN/MFA remote access, paper downtime; RPO ≤1 h / RTO ≤4 h |
| TBD-02 | Confirm sizing: OPD/day, concurrent users, doctors, lab/pharmacy volumes | Hospital Manager | Load-test design | Open | Baseline assumptions: 500/day, 100 users, 50 doctors, 800 lab tests, 1,500 Rx lines |
| TBD-03 | Hardware/network/printer/analyzer/modality inventory | IT Manager | Phase 1 | **Resolved 18 Dec 2026 (interim)** | Generic validated keyboard-scanner profiles; actual inventory to be recorded when supplied by IT |
| TBD-04 | Lab two-person verification feasibility per shift | Lab Manager | Phase 3 | Open | Enforce two-person rule; single-person exception needs policy |
| TBD-05 | Doctor registration-expiry blocking policy | Medical Director | Phase 2 | **Resolved 19 Dec 2026** | Expired registration blocks consultation finalization; only an authorized administrator may override with a mandatory reason and audit event. Booking remains allowed. See ADR-008. |
| TBD-06 | MRN format and uniqueness policy | Hospital Admin | Phase 1 | **Resolved 18 Dec 2026** | `HOSP-YYYY-000001` with check digit, non-reused, unique within hospital scope |
| TBD-07 | Queue priority, cancellation/no-show policy | Hospital Manager | Phase 2 | **Resolved 19 Dec 2026** | Explicit queue state transitions; no assumed priority category; priority is configurable, and cancellation/no-show require permitted actions with audit history. See ADR-009. |
| TBD-08 | Drug-interaction database licensing | Medical Director + Pharmacy Mgr | Phase 2 | **Resolved 19 Dec 2026** | Implement an interaction-provider port. Allergy and duplicate-therapy checks always run locally; unavailable interaction checking is displayed explicitly and never represented as passed. See ADR-010. |
| TBD-09 | Payment-before-service exceptions | Hospital Admin + Accounts | Phase 3 | Open | Baseline payment-before-service; `PaymentGate` default-allow adapter |
| TBD-10 | Generic substitution policy | Medical Director + Pharmacy Mgr | Phase 4 | Open | No substitution without approved policy and consent |
| TBD-11 | Consolidated vs department invoices | Accounts Head | Phase 6 | Open | One invoice per visit as interim; both are modelled |
| TBD-12 | Discount/refund approval limits by role | Hospital Admin + Accounts | Phase 6 | Open | Maker-checker with no self-approval; limits config-driven |
| TBD-13 | Tax/FBR invoicing applicability | Accounts Head + legal | Phase 6 | Open | Tax-inclusive/exclusive supported; no tax applied until approved |
| TBD-14 | Sensitive-report portal release policy | Medical Director | Phase 9 | Open (out of R1) | No portal release in R1 |
| TBD-15 | Support hours/SLA and hypercare terms | Hospital Admin + vendor | Contract | Open | — |
| TBD-16 | Legal: retention, breach notification, data-protection duties | Hospital legal advisor | Go-live | Open | No auto-delete before retention expiry |
| TBD-17 | Historical record migration depth | Hospital Admin + IT | Phase 8 | Open | Minimum: demographics/MRN index |

## B. Enterprise TBDs — SRS §13 (out of R1, listed for completeness)

V4-TBD-01 tenant boundary · 02 modules in first paid release · 03 enterprise volumes ·
04 chart of accounts/fiscal policy · 05 payer contracts · 06 clinical protocols ·
07 HR/payroll rules · 08 device/interface inventory · 09 federation/retention/breach ·
10 service tiers/RPO/RTO/DR · 11 master-data owners/data quality · 12 QMS/accreditation framework.
Owners and gates are in SRS §13 and PRD §16.4. None block R1.

## C. Document conflicts and findings

| ID | Finding | Owner / gate | Resolution status |
| --- | --- | --- | --- |
| F-01 | SAD §8 says "OIDC/OAuth2 where supported; otherwise server-managed sessions"; SRS §3.4 + AUTH-005 require JWT + rotating refresh with reuse detection | Solution Architect; Phase 1 | **Resolved by ADR-004** — follow SRS |
| F-02 | TBD numbering drift: SAD §13, ERD §9, UI/UX §14 and Stack §13 use TBD-10 for tax/FBR; SRS uses TBD-10 = generic substitution, TBD-13 = tax/FBR | Document owner; Phase 1 | **Resolved by ADR-005** — SRS numbering wins |
| F-03 | SRS file named v4.0 contains "Version 3.0" header and two contradictory end statements (v2.0 and v3.0); SRS §14 flags this | Document owner; before baseline sign-off | Open — normalise document metadata |
| F-04 | Starter SQL lacks 16 ERD R1 tables (see Phase 0 report) and session/refresh-token storage; SQL adds `approval_requests` and `outbox_events` not in the ERD R1 catalogue | DBA; per phase | Open — add by Alembic migration in the phase that needs them; ERD names win |
| F-05 | Pharmacy purchases: ERD has `pharmacy_purchases`; procurement has `goods_receipts` — one GRN model or two? | Solution Architect + Pharmacy Manager; Phase 4 | **Resolved by ADR-006** — two models |
| F-06 | How pharmacy POS takes payment before Phase 6 billing lands | Solution Architect + Accounts; Phase 4 | **Resolved by ADR-007** — tagged interim receipts |
| F-07 | QA §2/§7 cite SRS §12.2 (V4 enterprise release exit criteria) for R1 Must-requirement and release gates; R1 gates are SRS §4.5 / acceptance items 51–61 | QA document owner; before Phase 1 QA gate | Open — citation drift, correct in EHP-QA-001 |
| F-08 | EHP-QA-001 §1 lists 8 authority levels (omits Phase Plan and prototype); AGENTS.md §1 has 10 ranks | QA document owner | Open — align lists; relative order is consistent |
| F-09 | EHP-QA-001 adds `pytest-bdd` and `playwright-bdd`; Stack §10 must be updated to v1.1 | Stack owner; Phase 1 tooling | **Resolved** — Stack v1.1 approved 18 Dec 2026; pin in 1.1 lockfiles |
| F-10 | Branch-ready `hospital_id`/`branch_id` model is not SaaS tenant isolation; tenant boundary unresolved | Sponsor + IT (V4-TBD-01) | Out of R1; enforce branch scoping in tests now |
| F-11 | SRS §14: R1 rounding rule must be reconciled with tax, credit notes, FX, GL posting and payer adjustments into one accounting policy | Finance Head; Phase 6 | Out of R1 billing scope; keep `Decimal` and line-level rounding |
| F-12 | Starlette deprecation warning: `httpx` with `TestClient` is deprecated in favour of `httpx2` | Backend owner; Phase 1.2 | Non-blocking warning; review at the next dependency bump |

## D. Decisions already fixed by document authority (no further choice)

- R1 scope excludes IPD, ER, OT, ICU, Blood Bank, Finance ERP, RCM, HR, portal/mobile, analyzers/PACS and multi-branch operation (SRS §1.2).
- Architecture is a modular monolith; PostgreSQL is the system of record (SAD ADR-001/002).
- Money uses `NUMERIC(18,2)`/`Decimal`; timestamps UTC stored, Asia/Karachi displayed; currency PKR.
- Corrections are addenda / credit notes / compensating transactions; no hard delete of regulated records.
- Test data in dev/QA is synthetic only; QA verification is independent of code authorship (EHP-QA-001 §2).

## E. Decision log — 18 Dec 2026 (user, in session)

| Item | Decision |
| --- | --- |
| TBD-01 | On-premise deployment: Compose + MinIO on hospital LAN, VPN/MFA for remote, paper downtime; RPO ≤1 h / RTO ≤4 h |
| TBD-03 | Generic validated keyboard-scanner profiles; real hardware inventory to be recorded when supplied |
| TBD-06 | MRN `HOSP-YYYY-000001` with check digit, non-reused |
| ADR-004 | JWT + rotating refresh with reuse detection (SRS model) |
| ADR-005 | SRS TBD numbering authoritative; tax/FBR is TBD-13 |
| ADR-006 | Two GRN models: `pharmacy_purchases` + `goods_receipts` |
| ADR-007 | Tagged interim POS receipts in Phase 4, reconciled into shifts in Phase 6 |
| Stack | EHP-STACK-001 approved as baseline v1.1, including `pytest-bdd` and `playwright-bdd` |

Formal named-role signatures on the source documents are still to be collected; the
blocking decisions above are recorded and Phase 1 sub-phase 1.1 is authorised.
