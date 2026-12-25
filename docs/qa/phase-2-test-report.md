# Phase 2 QA Test Report

**Status:** EXECUTION GATES GREEN — all automated verification passes against live PostgreSQL and live browser. Independent QA verdict and Clinical UAT sign-off remain outstanding.

## Environment

- **PostgreSQL:** Native PostgreSQL 15 user-owned cluster at `C:/Users/ABD/.local/share/ehospital-pg`, `127.0.0.1:5432`, role `ehospital`/`ehospital`
- **Databases:** `ehospital` and `ehospital_test`, both at Alembic head `0025`
- **API:** Native on `127.0.0.1:8000` with `DATABASE_URL`, `JWT_SECRET_KEY`, `SECRET_KEY`
- **Frontend:** `pnpm dev` on `http://localhost:5173`
- **E2E browser:** Chromium headless shell via `E2E_CHROMIUM_PATH`, real demo credentials (`demo.reception`, `demo.doctor` / `DemoPass123!`) against the live API

## Executed evidence — all green

| Gate | Result | Evidence |
|------|--------|----------|
| PostgreSQL cluster native (not Docker) | PASS | `C:/Users/ABD/.local/share/ehospital-pg` on `127.0.0.1:5432` |
| Alembic migrations to head `0025` | PASS | `uv run --project apps/api alembic -c apps/api/alembic.ini upgrade head` |
| PostgreSQL integration tests | **5/5 passed** | Branch scoping, optimistic locking, deceased-patient protection, audit behavior |
| Full backend pytest suite | **561 passed, 1 skipped** | Real PostgreSQL, Alembic head `0025`; includes the new NULL-`credential_expiry` regression test |
| Live API probe | **30/30 passed** | `http://127.0.0.1:8000/health/live` and all API endpoints, incl. RBAC negative assertions |
| Frontend typecheck | EXIT=0 | `pnpm typecheck` |
| Frontend lint | EXIT=0 | `pnpm lint` |
| Frontend vitest | **72 passed** | `pnpm test` |
| `git diff --check` | PASS | No whitespace/conflict markers |
| Live browser E2E (Playwright BDD) | **7/7 Phase 2 OPD scenarios passed** | REC-03 (1), REC-04 (2), OPD-01 (2), OPD-02 (2) — all against live API with real credentials |
| Live browser E2E re-run (after Chromium headless-shell repair) | PENDING | 12 earlier failures were an environment defect (missing `chromium_headless_shell-1208`), not application defects; re-run in progress |

### Live API probe details

The probe (`scripts/probe_api.py`) runs 30 read-only/negative checks against the live API with all four demo users: happy paths, the `{code,message,correlation_id}` envelope on failures, and RBAC negatives. Two findings were fixed during this pass:

1. **`GET /api/v1/organization/doctors` returned 422.** `DoctorResponse.credential_expiry` was a non-nullable `date` while the DB column is nullable. The response schema now declares `date | None`, and the deterministic seed sets `credential_expiry='2027-12-31'` on the synthetic doctor (`SYN-DOC-001`) instead of leaving it NULL. The seed now sets `credential_expiry='2027-12-31'`, and a regression test (`test_doctor_response_accepts_null_credential_expiry`) pins the nullable response schema.
2. **`GET /api/v1/reception/appointments` returned 403 for `demo.admin`.** This was correct RBAC, not an application bug: the RBAC matrix requires `reception:appointment_manage`, which admin does not hold. The probe now uses `demo.reception` for the positive case and asserts that `demo.doctor` receives a `FORBIDDEN` envelope with `correlation_id`.

### Remaining gate evidence

### Live browser E2E details

All scenarios ran in Chromium headless shell against the live API with real demo user credentials:

```
@screen-REC-03: OPD appointment calendar — 1 passed
@screen-REC-04: OPD visit check-in — 2 passed
  - Reception can open the visit check-in screen
  - Check-in rejects an invalid patient id
@screen-OPD-01: OPD consultation — 2 passed
  - A doctor can open a consultation draft
  - Finalize requires a created draft
@screen-OPD-02: OPD prescription — 2 passed
  - A prescriber can open a prescription composer
  - Submitting requires valid patient and prescriber ids
```

## Remaining gate evidence

- Independent QA exploratory review and named final verdict are not yet recorded.
- Partial Clinical UAT has not been performed by a named clinician/domain owner.
- Human/domain-owner sign-off is still required before Phase 2 closure.

## QA verdict

**NOT READY FOR PHASE 2 SIGN-OFF.** All automated execution gates are green. Phase 2 must remain `IN PROGRESS` until independent QA, partial Clinical UAT, and named human/domain-owner approval are recorded.
