# Phase 3 — Domain-Owner Approvals and Human Sign-Off Record (Template)

**Status: NOT SIGNED OFF — TEMPLATE. No approvals or signatures have been recorded. This file must not be treated as an approval.**

**Purpose:** record the named human/domain-owner review required before Phase 3 can be closed. The AI implementation and automated gates are complete, but the human gates (independent QA verdict, Clinical UAT, named approvals) are outstanding.

## Evidence available for reviewers

- Phase 3 status and gate evidence: `docs/phases/phase-3-status.md`
- QA verification report: `docs/qa/phase-3-test-report.md` (verdict: NOT READY FOR PHASE 3 SIGN-OFF)
- Clinical UAT checklist: `docs/qa/phase-3-clinical-uat-checklist.md` (synthetic pack `SYNTH-UAT-P3`, UAT-01…UAT-15, unexecuted)
- Traceability matrix: `docs/traceability/matrix.csv` (LAB-004…LAB-010 implementation evidence)
- CI run `51646069586` on merge commit `d42981f` (backend, frontend, security SUCCESS)

## Required domain-owner approvals

Each approval requires a real named approver, role, date, reviewed revision, decision
(approved / approved with exceptions / rejected), and any exception details.

| Domain | Required approver name | Role | Reviewed revision | Date | Decision | Exceptions / notes |
| --- | --- | --- | --- | --- | --- | --- |
| Laboratory operations (catalogue, orders, results, reports) | | | | | | |
| Laboratory quality control & critical values | | | | | | |
| Audit, security & data integrity | | | | | | |

## Clinical UAT sign-off

| Field | Value |
| --- | --- |
| Reviewer name | |
| Reviewer role / organisation | |
| UAT pack | SYNTH-UAT-P3 |
| UAT execution date | |
| Test cases executed | UAT-01…UAT-15 (count: ) |
| Result (pass / fail) | |
| Open defects / limitations | |
| Clinical UAT gate decision | |

## Human review and security sign-off

| Field | Value |
| --- | --- |
| Reviewer name | |
| Reviewer role / organisation | |
| Review date | |
| Reviewed commit / revision | `d42981fc43280d5e373ce3911d5e27d08217361f` |
| Demo / review result (pass / fail) | |
| Security review result | |
| Open Critical/High findings | |
| Phase 3 gate decision | |

## Rules for closing the Phase 3 gate

1. All domain-owner rows above must be completed by real named approvers, or an
   explicit approved exception must be recorded.
2. Clinical UAT must be executed by a named clinician/domain owner using the
   `SYNTH-UAT-P3` pack. The AI did not execute it and did not produce results.
3. An independent QA final verdict must be recorded by a human QA owner.
4. No AI-generated signature, date, or approval is valid. Leave the fields blank
   until a human signs.
5. Phase 3 closes only when all rows are completed and the gate decision is
   APPROVED. Until then, the correct status is NOT SIGNED OFF.
