# Phase 0 — QA / Test Readiness Report

Doc: EHP-QA-001 v1.0 §7 "Phase 0 — Discovery & Decisions". Status: **prepared, awaiting sign-off**.
QA verdict: **CONDITIONAL** — the suite can be scaffolded, but several Must requirements
are not yet testable without a named decision. No test has been executed yet.

## 1. Testability review of Must requirements

Method per SRS §4.2: Test / Analysis / Demonstration / Inspection. A requirement is
testable when it has a measurable pass condition and no undecided policy in its path.

| Requirement family | Verification method (SRS §4.2) | Measurable pass condition | Blocking dependency |
| --- | --- | --- | --- |
| RBAC-001..004, AUTH-001..010 | Test + Inspection | Permission denied server-side; 403 audited; lockout after 5; rotation with reuse detection; deactivation revokes sessions | None — Phase 1 can proceed |
| ADM-001..004 | Test + Demonstration | Config persisted/versioned; effective-dated prices never alter old invoices; in-use master data deactivated only | TBD-05 (expiry blocking) affects ADM-003 assertions |
| REC-001..008 | Test + Demonstration | Unique MRN; duplicate warning + explicit confirmation; merge lineage + dual approval; search ≤2 s; deceased blocks orders | **TBD-06 — MRN format blocks REC-001 test data**; TBD-03 (hardware) affects barcode card demo |
| OPD-001..010 | Test + Inspection | Allergy hard warning; duplicate-therapy warning; Rx validity; finalized note immutable; addendum lineage | TBD-08 (interaction DB) → test the *displayed limitation*; TBD-05 (doctor expiry) |
| LAB-001..012 | Test + Analysis | Reference-range edges; abnormal/critical flags; verification identity; critical ack; amended report lineage | TBD-04 (two-person verification); TBD-09 (payment-before-service) |
| PHAR-001..012 | Test + Analysis | FEFO order; expired stock blocked; partial qty ≤ authorised; running balance; ledger = on-hand | TBD-10 (substitution) affects PHAR-005 assertions |
| RAD-001..009 | Test + Demonstration | Screening blocks procedure; approval by radiologist; critical finding acknowledged; addendum | None for core flow |
| BILL-001..009 | Test + Analysis | Decimal totals/rounding; discount limits; maker-checker; shift variance; no hard delete | TBD-11 (invoice model), TBD-12 (limits), TBD-13 (tax) |
| INV-001..004 | Test + Analysis | Every movement has ledger row; approval for adjustments; reconciliation | None |
| NOTIF-001..004 | Test + Inspection | Consent + opt-out; no PHI in message body; retry/dead-letter | Third-party accounts/templates (dependency, not a TBD) |
| RPT-001..003 | Analysis + Test | Every KPI equals hand-computed fixture value; drill-down; audited export | TBD-02 (load model) affects performance assertions only |
| AUD-001..004 | Inspection + Test | Append-only; no UPDATE/DELETE grant; search by actor/entity/date; break-glass review | TBD-16 (retention) affects retention test |
| PORT-001..003 | Test | — | **Out of R1** (Phase 2); no R1 gate |

Vague wording raised as open questions: "advance alerts" (ADM-003), "where configured"
(OPD-005, LAB-004, LAB-012), "where staffing allows" (segregation of duties), "per policy"
(REC/BILL/PHAR). Each has a named owner in `docs/open-questions.md`; the safe default is
to implement the control with a config flag and test the flag both ways.

Performance/availability figures (p95 ≤2 s, 99.5%, RPO ≤1 h / RTO ≤4 h) are provisional
until TBD-01/TBD-02 are signed, so their tests are recorded as **design targets**, not gates.

## 2. Environment and synthetic-data plan

| Environment | Data | Notes |
| --- | --- | --- |
| Local / Dev | Synthetic only | Docker Compose: API, worker, beat, PostgreSQL, Redis, MinIO, Mailpit |
| QA / Test | Synthetic | CI target; **real PostgreSQL with real migrations** — no DB mocking |
| UAT / Staging | Anonymised or synthetic | Topology identical to production |
| Production | Real | Restricted network; never copied back to non-production |

- Factories and deterministic seeds in `scripts/seed` and `tests/factories`; every failure reproducible.
- Versioned reference-data fixtures: reference ranges, medicine catalogue, tariffs — reviewed by domain owner.
- Integration tests use testcontainers/Compose PostgreSQL and apply migrations from empty and representative-volume databases (EHP-QA-001 §6).
- No patient data in any test environment; no PHI in logs or notification bodies.

## 3. Phase 1 BDD feature skeletons (to be driven by TDD underneath)

Backend (`apps/api/tests/features/<module>/`): `auth_login`, `mfa_totp`,
`session_refresh_rotation`, `rbac_permission_matrix`, `segregation_of_duties`,
`organization_admin`, `patient_registration`, `duplicate_detection_and_merge`,
`unknown_emergency_patient`, `guardian_and_consent`, `audit_append_only`.

Browser (`apps/web/e2e/features/<module>/`): `auth_login`, `patient_registration`.

Every scenario carries `@phase-1`, a requirement tag, `@screen-XXX-NN` for UI scenarios,
and `@security` / `@audit` / `@safety` where relevant. Step definitions are empty by
design — they must call application services or the API and contain no business logic.

## 4. Gates and CI mapping (for reference)

`make check`: lint → types → architecture contracts → unit → integration → contract →
BDD for completed phases → security scans → frontend lint/types/unit. Nightly adds
full E2E, axe and a performance smoke. Coverage: domain + application ≥90%, backend
overall ≥80%, frontend feature logic ≥80%. Zero open Critical/High at any gate.

## 5. Actions before Phase 1

1. Sign TBD-01, TBD-03, TBD-06 (Phase 1 blockers) — TBD-06 is required for REC-001 test data.
2. Approve the Stack, including the v1.1 addition of `pytest-bdd` and `playwright-bdd` (F-09).
3. Close ADR-004 (auth model) and ADR-005 (TBD numbering) — safe defaults proposed.
4. Correct QA doc citations F-07 and F-08.
5. Domain-owner review of `@security` feature files before Phase 1 UAT.

**Verdict:** CONDITIONAL PASS for readiness. A phase with a missing or failing QA report
cannot be presented for sign-off (AGENTS.md §7); this report exists, but the items above
must be closed before Phase 1 execution starts.
