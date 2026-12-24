# Phase 1 — RBAC matrix and security evidence

Status: **green** (Phase 1 gate: demo + security review).

## Enforcement model

- Authentication is `get_current_user` (JWT HS256, rotating refresh, server-side session).
- Every `/api/v1` route below runs `require_permissions(...)` **on the server** before any handler work.
- Denials are written to the append-only `audit_logs` table as `access:denied` with the required and missing codes, then returned as a flat `FORBIDDEN` envelope (403).
- Unauthenticated requests are rejected with 401 before permission evaluation.
- Patient reads/writes are additionally scoped to `actor.hospital_id` and `actor.branch_id`; cross-tenant and cross-branch object IDs return `NOT_FOUND` (404).
- AUD-002: `audit_logs` is append-only (UPDATE/DELETE/TRUNCATE blocked) and hash-chained in PostgreSQL (migration `0006_audit_hardening`).

## Route → permission matrix

| Method | Path | Required permission(s) |
|---|---|---|
| DELETE | `/api/v1/organization/departments/{department_id}` | `organization:manage` |
| DELETE | `/api/v1/organization/services/{service_id}` | `organization:manage` |
| DELETE | `/api/v1/roles/{role_id}/users/{user_id}` | `user:manage`, `role:manage` |
| GET | `/api/v1/auth/me` | authenticated only |
| GET | `/api/v1/auth/sessions` | authenticated only |
| GET | `/api/v1/organization/branches` | `organization:read` |
| GET | `/api/v1/organization/departments` | `organization:read` |
| GET | `/api/v1/organization/doctors` | `organization:read` |
| GET | `/api/v1/organization/doctors/credential-alerts` | `organization:read` |
| GET | `/api/v1/organization/hospital` | `organization:read` |
| GET | `/api/v1/organization/hospital/settings` | `organization:read` |
| GET | `/api/v1/organization/hospital/settings/history` | `organization:read` |
| GET | `/api/v1/organization/services` | `organization:read` |
| GET | `/api/v1/organization/services/{service_id}/price` | `organization:read` |
| GET | `/api/v1/organization/services/{service_id}/prices` | `organization:read` |
| GET | `/api/v1/organization/staff` | `organization:read` |
| GET | `/api/v1/patients/search` | `patient:read` |
| GET | `/api/v1/patients/{patient_id}` | `patient:read` |
| GET | `/api/v1/patients/{patient_id}/duplicates` | `patient:read` |
| GET | `/api/v1/patients/{patient_id}/timeline` | `patient:read` |
| GET | `/api/v1/permissions` | `role:manage` |
| GET | `/api/v1/roles` | `role:manage` |
| GET | `/api/v1/users` | `user:manage` |
| GET | `/api/v1/users/{user_id}` | `user:manage` |
| GET | `/api/v1/users/{user_id}/login-history` | `user:manage` |
| PATCH | `/api/v1/organization/branches/{branch_id}` | `organization:manage` |
| PATCH | `/api/v1/organization/departments/{department_id}` | `organization:manage` |
| PATCH | `/api/v1/organization/doctors/{doctor_id}` | `organization:manage` |
| PATCH | `/api/v1/organization/hospital/profile` | `organization:manage` |
| PATCH | `/api/v1/organization/services/{service_id}` | `organization:manage` |
| PATCH | `/api/v1/organization/staff/{staff_id}` | `organization:manage` |
| PATCH | `/api/v1/patients/{patient_id}` | `patient:write` |
| POST | `/api/v1/auth/change-password` | authenticated only |
| POST | `/api/v1/auth/login` | authenticated only |
| POST | `/api/v1/auth/logout` | authenticated only |
| POST | `/api/v1/auth/refresh` | authenticated only |
| POST | `/api/v1/auth/sessions/revoke-all` | authenticated only |
| POST | `/api/v1/auth/totp/disable` | authenticated only |
| POST | `/api/v1/auth/totp/enroll` | authenticated only |
| POST | `/api/v1/auth/totp/enroll/begin` | authenticated only |
| POST | `/api/v1/organization/branches` | `organization:manage` |
| POST | `/api/v1/organization/branches/{branch_id}/deactivate` | `organization:manage` |
| POST | `/api/v1/organization/departments` | `organization:manage` |
| POST | `/api/v1/organization/departments/{department_id}/deactivate` | `organization:manage` |
| POST | `/api/v1/organization/doctors` | `organization:manage` |
| POST | `/api/v1/organization/doctors/{doctor_id}/deactivate` | `organization:manage` |
| POST | `/api/v1/organization/services` | `organization:manage` |
| POST | `/api/v1/organization/services/{service_id}/deactivate` | `organization:manage` |
| POST | `/api/v1/organization/services/{service_id}/prices` | `organization:manage` |
| POST | `/api/v1/organization/staff` | `organization:manage` |
| POST | `/api/v1/organization/staff/{staff_id}/deactivate` | `organization:manage` |
| POST | `/api/v1/patients/` | `patient:write` |
| POST | `/api/v1/patients/merge` | `patient:merge`, `organization:manage` |
| POST | `/api/v1/patients/temporary` | `patient:emergency` |
| POST | `/api/v1/patients/{patient_id}/break-glass` | `patient:break_glass` |
| POST | `/api/v1/patients/{patient_id}/consents` | `patient:write` |
| POST | `/api/v1/patients/{patient_id}/deceased` | `patient:write` |
| POST | `/api/v1/roles` | `role:manage` |
| POST | `/api/v1/roles/{role_id}/users/{user_id}` | `user:manage`, `role:manage` |
| POST | `/api/v1/users` | `user:manage` |
| POST | `/api/v1/users/{user_id}/deactivate` | `user:manage` |
| POST | `/api/v1/users/{user_id}/reset-password` | `user:manage` |
| POST | `/api/v1/users/{user_id}/unlock` | `user:manage` |
| PUT | `/api/v1/organization/hospital/settings` | `organization:manage` |
| PUT | `/api/v1/roles/{role_id}/permissions` | `role:manage` |

## Public endpoints (no token required)

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/totp/enroll/begin` (enrollment challenge; completion requires a token)
- `GET /health/live`, `GET /health/ready`

## Executable evidence

- `apps/api/tests/api/test_rbac_matrix.py::test_matrix_covers_every_api_route` — fails if a route is added or removed without updating this matrix.
- `...::test_all_protected_routes_reject_anonymous_requests` — 62 protected routes return 401 without a token.
- `...::test_denials_return_403_and_are_audited` — permission denials return 403 and append an `access:denied` audit event.
- `apps/api/tests/api/test_patient_api.py` — patient 401/403, cross-tenant and cross-branch IDOR, hostile input, audit and segregation-of-duties cases.
- `apps/api/tests/integration/test_kernel_postgres.py` — append-only trigger, TRUNCATE guard and hash-chain verification (runs in CI with PostgreSQL).

## Segregation of duties

- `POST /api/v1/patients/merge` requires **both** `patient:merge` and `organization:manage` at the API boundary; the service re-checks both codes.
- Role assignment/removal requires **both** `user:manage` and `role:manage`.
- Break-glass access requires `patient:break_glass` plus a non-empty reason and is time-limited (1–60 minutes) and audited.

**Care-relationship read-gating scope limitation (RBAC-003):** `PatientAccessService` implements
care-relationship checks and break-glass windows, but Phase 1 invokes it from the break-glass
route only. `GET /api/v1/patients/search`, `/patients/{id}`, `/duplicates`, and `/timeline`
require `patient:read` plus hospital/branch scoping; they do not enforce that a doctor has a
care relationship with the patient. RBAC-003 is therefore **PARTIAL** and requires explicit
human acceptance before Phase 1 closure. This is documented scope, not an unverified green claim.

**Scope note (honest):** the Phase 1 controls above are *dual-permission* checks — a single
authenticated actor must hold both codes at request time. They are **not** a two-distinct-human
maker/checker workflow (different users approving at different times). There is no separate
approver identity recorded for merge or role assignment in Phase 1. If policy requires two
distinct people, that is a Phase 2 control and must be signed off as such; it is not claimed
here.

## Deceased-patient guard scope (REC-007)

- `POST /api/v1/patients/{patient_id}/deceased` sets status `DECEASED` with `deceased_at` and
  `deceased_source` and is audited (permission `patient:write`).
- The guard that prevents new care is the **domain-level** `Patient.ensure_accepts_new_care()`.
  In Phase 1 there are no appointment/order services to call it from, so it is exercised by
  unit/BDD tests and enforced at the patient aggregate, **not** wired into any downstream
  clinical workflow. That wiring is out of scope for Phase 1 and is not claimed as complete.

## Phase 3.1 — Laboratory catalogue routes (LAB-001)

| Method | Path | Required permission(s) |
|---|---|---|
| GET | `/api/v1/lab/tests` | `lab:catalogue_read` |
| POST | `/api/v1/lab/tests` | `lab:catalogue_manage` |
| PATCH | `/api/v1/lab/tests/{lab_test_id}` | `lab:catalogue_manage` |
| POST | `/api/v1/lab/tests/{lab_test_id}/deactivate` | `lab:catalogue_manage` |
| GET | `/api/v1/lab/profiles` | `lab:catalogue_read` |
| POST | `/api/v1/lab/profiles` | `lab:catalogue_manage` |
| PATCH | `/api/v1/lab/profiles/{lab_profile_id}` | `lab:catalogue_manage` |
| GET | `/api/v1/lab/parameters` | `lab:catalogue_read` |
| POST | `/api/v1/lab/parameters` | `lab:catalogue_manage` |
| PATCH | `/api/v1/lab/parameters/{parameter_id}` | `lab:catalogue_manage` |
| GET | `/api/v1/lab/reference-ranges` | `lab:catalogue_read` |
| POST | `/api/v1/lab/reference-ranges` | `lab:catalogue_manage` |
| GET | `/api/v1/lab/imports` | `lab:catalogue_read` |
| POST | `/api/v1/lab/imports` | `lab:catalogue_manage` |
| POST | `/api/v1/lab/imports/{import_id}/approve` | `lab:catalogue_approve` |
| POST | `/api/v1/lab/imports/{import_id}/reject` | `lab:catalogue_approve` |

Staged imports require department-head sign-off by a user different from the stager; `approval_note` must be non-blank. Optimistic locking via `version` returns 409 on stale update.
