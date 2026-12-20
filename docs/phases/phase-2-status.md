# Phase 2 — OPD Status and Gate Evidence

**Status:** **BLOCKED — planning only; implementation not started.**

## Authority and transition

Phase 1 is not closed. Phase 1 executable evidence is now green: PostgreSQL-backed backend suite (410 passed, 1 intentionally skipped), RBAC route matrix, branch isolation, patient-search performance PASS at 1,825,000 synthetic rows (worst p95 327.09 ms), and the complete Playwright journey (login → role-filtered shell → registration → duplicate warning → populated timeline, 5 browser scenarios passed). The Phase 1 gate still lacks named domain-owner approvals and human demo/security sign-off (see `docs/approvals/phase-1-approvals.md`). Phase 2 follows EHP-PHASE-001 §6 and is limited to OPD: schedules and appointments, visits/tokens/queue, consultation, the medicine catalogue slice, e-prescriptions/safety, and the order composer.

## Accepted policy decisions

- TBD-05 — doctor registration expiry: ADR-008
- TBD-07 — queue priority/cancellation/no-show: ADR-009
- TBD-08 — interaction provider boundary: ADR-010

## Scope boundaries

Phase 2 does not implement laboratory result workflows, radiology workflows, pharmacy stock/dispensing/POS/procurement, billing, portals/mobile, or analyzer/PACS integrations. LIS/RIS and PaymentGate contracts may be prepared only where required by the order composer.

## Gate

The Phase 2 exit gate is partial Clinical UAT. Evidence will be added only from executed tests and review: real PostgreSQL migrations/integration, RBAC and branch isolation, clinical safety, immutable consultation/prescription history, frontend accessibility, API contract checks, performance baseline, and UAT sign-off.

## Implementation status

- [ ] Phase 1 human sign-off recorded (pending — named domain-owner approvals and human demo/security review are required; see `docs/approvals/phase-1-approvals.md`)
- [x] OPD policy decisions recorded
- [ ] Traceability rows
- [ ] BDD scenarios
- [ ] Schedules and appointments
- [ ] Visits, tokens and queue
- [ ] Consultation
- [ ] Medicine catalogue slice
- [ ] E-prescription and safety
- [ ] Order composer
- [ ] Phase 2 QA report
- [ ] Partial Clinical UAT
