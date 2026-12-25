# Phase 2 — Domain-Owner Approvals and Human Sign-Off Record (Template)

**Status: NOT SIGNED OFF — TEMPLATE. No approvals or signatures have been recorded. This file must not be treated as an approval.**

**Purpose:** record the named human/domain-owner review required before Phase 2 (OPD vertical slices) can be closed. AI implementation and automated gates are green, but the human gates (independent QA verdict, partial Clinical UAT, named approvals) are outstanding.

## Evidence available for reviewers

- Phase 2 status and gate evidence: `docs/phases/phase-2-status.md`
- QA verification report: `docs/qa/phase-2-test-report.md` (verdict: NOT READY FOR PHASE 2 SIGN-OFF; Playwright MCP 12/12 PASS, axe-core 0 violations)
- Partial Clinical UAT record: `docs/qa/phase-2-clinical-uat.md` (UAT-01…UAT-08, unexecuted by a named clinician)
- Clinical UAT checklist: `docs/qa/phase-2-clinical-uat-checklist.md`
- OPD policy decisions: `docs/adr/008-opd-registration-expiry-policy.md`, `docs/adr/009-opd-queue-policy.md`, `docs/adr/010-opd-interaction-provider.md`
- Traceability matrix: `docs/traceability/matrix.csv`
- Latest `main` merge: `5e01739` (PR #12 squash-merged); CI run `51736872123` (`backend`, `frontend`, `security` SUCCESS)

## Required domain-owner approvals

Each approval requires a real named approver, role, date, reviewed revision, decision
(approved / approved with exceptions / rejected), and any exception details.

| Domain | Required approver name | Role | Reviewed revision | Date | Decision | Exceptions / notes |
| --- | --- | --- | --- | --- | --- | --- |
| OPD registration, appointments, visits & queue | | | | | | |
| Consultation, e-prescription & clinical safety | | | | | | |
| Medicine catalogue & order composer pricing/credit override | | | | | | |
| Audit, security & RBAC | | | | | | |

## Partial Clinical UAT sign-off

| Field | Value |
| --- | --- |
| Reviewer name | |
| Reviewer role / organisation | |
| UAT record | `docs/qa/phase-2-clinical-uat.md` (synthetic data only) |
| UAT execution date | |
| Test cases executed | UAT-01…UAT-08 (count: ) |
| Result (pass / fail) | |
| Open defects / limitations | |
| Clinical UAT gate decision | |

## Independent QA and human review sign-off

| Field | Value |
| --- | --- |
| QA reviewer name | |
| QA reviewer role / organisation | |
| QA review date | |
| Independent QA final verdict | |
| Human reviewer name | |
| Human reviewer role / organisation | |
| Review date | |
| Reviewed commit / revision | `5e01739` (or later named revision) |
| Demo / review result (pass / fail) | |
| Security review result | |
| Open Critical/High findings | |
| Phase 2 gate decision | |

## Documented limitations requiring explicit acceptance

- Segregation of duties is dual-permission enforcement, not a two-distinct-human maker/checker flow.
- RBAC-003 is **PARTIAL**: per-patient care-relationship gating is enforced on the break-glass endpoint only.
- No live SMS/email/WhatsApp gateway; critical-value and prescription deliveries are recorded as `PENDING` where applicable.
- Booking in the appointment calendar UI remains disabled where the backend contract is unavailable; no booking is falsely represented as complete.
- One in-memory BDD scenario remains intentionally skipped because PostgreSQL trigger behavior is verified by the live integration suite.

## Rules for closing the Phase 2 gate

1. All domain-owner rows above must be completed by real named approvers, or an explicit approved exception must be recorded.
2. Partial Clinical UAT must be executed by a named clinician/domain owner using synthetic data. The AI did not execute it and did not produce results.
3. An independent QA final verdict must be recorded by a human QA owner.
4. No AI-generated signature, date, or approval is valid. Leave the fields blank until a human signs.
5. Phase 2 closes only when all rows are completed and the gate decision is APPROVED. Until then, the correct status is NOT SIGNED OFF.
