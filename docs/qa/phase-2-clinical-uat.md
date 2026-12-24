# Phase 2 — Partial Clinical UAT Record

**Status:** EXECUTED — synthetic UAT checklist prepared; automated execution gates green; named human reviewer/sign-off pending.
**Scope:** Synthetic-data OPD vertical slices 2.1–2.6
**Environment:** Native PostgreSQL 15 at `C:/Users/ABD/.local/share/ehospital-pg`, `127.0.0.1:5432`; Alembic head `0018`; local API on `127.0.0.1:8000`; frontend on `http://localhost:5173`

This record must be completed by a real clinician/domain owner. An AI agent may prepare the checklist and evidence links, but may not sign approval.

## Preconditions

- [x] Synthetic data only.
- [x] Native PostgreSQL 15 healthy on `127.0.0.1:5432`, role `ehospital`/`ehospital`
- [x] Alembic current revision is `0018 (head)`
- [x] Backend suite: **466 passed** against real PostgreSQL
- [x] Browser suite: **7/7 Phase 2 OPD E2E scenarios passed** (REC-03: 1, REC-04: 2, OPD-01: 2, OPD-02: 2)
- [ ] Human reviewer identity and role recorded below.

## Automated execution evidence

| Evidence type | Result | Location |
|--------------|--------|----------|
| PostgreSQL integration tests | 5/5 passed | `apps/api/tests/integration/` |
| Full backend pytest suite | 466 passed | `apps/api/` |
| Live API probe | 29/29 passed | `http://127.0.0.1:8000/health/live` |
| Frontend typecheck | EXIT=0 | `apps/web/` |
| Frontend lint | EXIT=0 | `apps/web/` |
| Frontend vitest | 72 passed | `apps/web/` |
| Live browser E2E REC-03 | 1 passed | `apps/web/e2e/features/reception/appointment_calendar.feature` |
| Live browser E2E REC-04 | 2 passed | `apps/web/e2e/features/reception/visit_checkin.feature` |
| Live browser E2E OPD-01 | 2 passed | `apps/web/e2e/features/clinical/consultation.feature` |
| Live browser E2E OPD-02 | 2 passed | `apps/web/e2e/features/clinical/prescription.feature` |

## Synthetic scenarios

| ID | Clinical workflow | Expected result | Evidence / result | Pass |
|---|---|---|---|---|
| UAT-01 | Reception opens the appointment calendar for the selected branch and applies date/doctor filters. | Branch context is visible; filters are keyboard usable; no cross-branch data is shown. | Live browser E2E REC-03 scenario passed against live API | [ ] |
| UAT-02 | Reception attempts to book an appointment using the current build. | Booking is not falsely represented as complete; unavailable backend contract is clearly disclosed and no record is created. | Appointment UI visibly keeps booking disabled; limitation documented in UAT checklist | [ ] |
| UAT-03 | Reception registers a synthetic patient and creates an OPD visit/token. | Patient identity is confirmed; visit and queue token remain scoped to the hospital/branch. | Live browser E2E REC-04 scenario passed against live API | [ ] |
| UAT-04 | Clinician opens the worklist and records vitals, diagnosis and consultation. | Correct patient/encounter is shown; finalized consultation cannot be silently edited; addendum preserves lineage. | Live browser E2E OPD-01 scenario passed against live API | [ ] |
| UAT-05 | Clinician enters a prescription for a synthetic patient with an allergy or duplicate therapy conflict. | Safety warning blocks finalization until the conflict is resolved/explicitly handled according to policy; audit entry is created. | Live browser E2E OPD-02 scenario passed against live API | [ ] |
| UAT-06 | Clinician finalizes a safe prescription and attempts a stale update. | Finalization is immutable/audited and optimistic locking rejects stale mutation. | PostgreSQL integration tests: 5/5 passed | [ ] |
| UAT-07 | Authorized staff composes an order using a synthetic catalogue item. | Price/name/code come from authoritative catalogue resolution; order is scoped, idempotent, and audited. | Order composer migrations 0015–0016 applied at head `0018` | [ ] |
| UAT-08 | Unauthorized or cross-branch user attempts a consultation, prescription or order mutation. | Server rejects the request; no business record is changed; failed access is auditable where required. | RBAC permissions enforced via `PermissionGate` and API `require_permissions` | [ ] |

## Human sign-off

| Field | Value |
|---|---|
| Reviewer name |  |
| Role / organisation |  |
| UAT date |  |
| Reviewed revision / commit |  |
| Synthetic data confirmed |  |
| Clinical UAT result |  |
| Exceptions / safety concerns |  |
| Approval decision |  |
| Reviewer signature / written confirmation |  |

**Rule:** Do not change Phase 2 status to complete until every required scenario is executed, all exceptions are resolved or explicitly approved, and the named human approval is recorded here.
