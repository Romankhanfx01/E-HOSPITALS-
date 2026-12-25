# Phase 2 — OPD Status and Gate Evidence

**Status:** **IN PROGRESS — all automated execution gates are green; independent QA verdict, partial Clinical UAT execution, and named human sign-off remain outstanding.**

## Authority and transition

Phase 1 is closed with human demo/security review, four domain-owner approvals, and explicit acceptance of documented limitations recorded in `docs/approvals/phase-1-approvals.md`. Phase 1 executable evidence is green: PostgreSQL-backed backend suite, RBAC route matrix, branch isolation, patient-search performance PASS at 1,825,000 synthetic rows, and the complete Playwright journey (5 browser scenarios passed). Phase 2 follows EHP-PHASE-001 §6 and is limited to OPD: schedules and appointments, visits/tokens/queue, consultation, the medicine catalogue slice, e-prescriptions/safety, and the order composer.

## Accepted policy decisions

- TBD-05 — doctor registration expiry: ADR-008
- TBD-07 — queue priority/cancellation/no-show: ADR-009
- TBD-08 — interaction provider boundary: ADR-010

## Scope boundaries

Phase 2 does not implement laboratory result workflows, radiology workflows, pharmacy stock/dispensing/POS/procurement, billing, portals/mobile, or analyzer/PACS integrations. LIS/RIS and PaymentGate contracts may be prepared only where required by the order composer.

## Gate

The Phase 2 exit gate is partial Clinical UAT. Evidence will be added only from executed tests and review: real PostgreSQL migrations/integration, RBAC and branch isolation, clinical safety, immutable consultation/prescription history, frontend accessibility, API contract checks, performance baseline, and UAT sign-off.

## Implementation status

- [x] Phase 1 human and domain-owner sign-off recorded (`docs/approvals/phase-1-approvals.md`)
- [x] OPD policy decisions recorded (ADR-008, ADR-009, ADR-010)
- [x] 2.1 traceability baseline added to `docs/traceability/matrix.csv`
- [x] Initial 2.1 BDD scenarios added for API and browser coverage
- [x] 2.1 domain/application/repository foundation: schedule rules, appointment lifecycle, PostgreSQL appointment repository, migration 0009, focused unit tests (API wiring and full schedule use cases done in the OPD vertical slices)
- [x] Visits, tokens and queue: migration 0010, scoped domain/application/API foundation, unit coverage, and live evidence — full suite at head `0025` plus E2E 7/7 (REC-03, REC-04); Clinical UAT pending
- [x] Consultation vertical slice: scoped worklist, vitals, ICD-10 diagnosis entry, finalization, immutable addendum; migration 0011, unit/API/BDD foundation, and live evidence (full suite, E2E 7/7 OPD-01); Clinical UAT UAT-01…UAT-15 pending
- [x] Medicine catalogue slice: migration 0012, scoped API, lifecycle permissions, audit behavior, and frontend catalogue screen
- [x] E-prescription and safety: migration 0013, scoped creation/finalization, allergy/duplicate-therapy checks, interaction-provider boundary, optimistic locking, and audit behavior
- [x] Order composer: migrations 0015–0016, PostgreSQL persistence, scoped ownership, authoritative service/pricing resolution, idempotency, permissioned credit override, and frontend submission workflow
- [x] Native PostgreSQL 15 user-owned cluster at `C:/Users/ABD/.local/share/ehospital-pg` on `127.0.0.1:5432`, Alembic head `0025`
- [x] Full pytest suite: **561 passed, 1 skipped** against real PostgreSQL (includes the new NULL-`credential_expiry` regression test)
- [x] Live API probe: **30/30 passed**
- [x] PostgreSQL integration tests: **5 passed** (branch scoping, optimistic locking, deceased-patient protection, audit behavior)
- [x] Live API probe: **30/30 passed** (includes RBAC negative checks and the `{code,message,correlation_id}` envelope)
  - Probe findings fixed: `DoctorResponse.credential_expiry` now nullable in the response schema and seeded as `2027-12-31`; the admin 403 on appointments was verified as correct RBAC (admin lacks `reception:appointment_manage`), so the probe uses `demo.reception` for the positive case and a `FORBIDDEN` assertion for `demo.doctor`
- [x] Frontend `pnpm typecheck`: EXIT=0; `pnpm lint`: EXIT=0; vitest: **72 passed**
- [x] Live browser E2E (Playwright, Chromium, real API credentials): **7/7 Phase 2 OPD scenarios passed**
  - REC-03 appointment calendar: 1 passed
  - REC-04 visit check-in: 2 passed (open check-in screen; reject invalid patient id)
  - OPD-01 consultation: 2 passed (open draft; finalize requires draft)
  - OPD-02 prescription: 2 passed (open composer; validate patient/prescriber ids)
- [ ] Independent QA final verdict — review evidence and exploratory behavior pending
- [ ] Partial Clinical UAT — execute `docs/qa/phase-2-clinical-uat.md`; clinician/domain-owner sign-off pending
- [ ] Named human/domain-owner approval — not yet recorded
