# Phase 1 — Domain-Owner Approvals and Human Sign-Off Record

**Status: PENDING — NOT APPROVED.**

No named domain-owner approvals or human demo/security sign-off have been recorded yet.
This file is a blank sign-off record; entries must only be filled in by real named humans
after reviewing the executed evidence and demo. Do not pre-fill or simulate names,
decisions, or dates.

## Evidence available for reviewers

- Phase 1 status and gate evidence: `docs/phases/phase-1-status.md`
- QA/test and security report: `docs/qa/phase-1-test-report.md`
- RBAC route matrix: `docs/security/phase-1-rbac-matrix.md`
- Patient-search performance evidence (PASS, 1,825,000 synthetic rows, worst p95 327.09 ms):
  `docs/qa/phase-1-patient-search-performance.md`
- Demo seed (synthetic only): `scripts/seed/phase1_demo_seed.py`

## Required domain-owner approvals

Each approval requires a real named approver, role, date, reviewed revision, decision
(approved / approved with exceptions / rejected), and any exception details.

| Domain | Required approver name | Role | Reviewed revision | Date | Decision | Exceptions / notes |
| --- | --- | --- | --- | --- | --- | --- |
| Identity & security | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ |
| Organization & admin | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ |
| Patient & reception | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ |
| Audit & security | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ |

## Human demo and security review sign-off

| Field | Value |
| --- | --- |
| Reviewer name | _pending_ |
| Reviewer role / organisation | _pending_ |
| Demo date | _pending_ |
| Reviewed commit / revision | _pending_ |
| Demo result (pass / fail) | _pending_ |
| Security review result | _pending_ |
| Open Critical/High findings | _pending_ |
| Phase 1 gate decision | _pending_ |

## Rules for closing the Phase 1 gate

1. All four domain-owner rows above must be completed by real named approvers, or an
   explicit approved exception must be recorded.
2. The human demo and security review must be performed and signed off by a real human
   reviewer, not by an AI agent or simulated reviewer.
3. Only after both conditions are met may the Phase 1 status change from
   `PENDING / NOT CLOSED` to closed and Phase 2 implementation begin.
4. Phase 2 remains blocked until this record is complete.
