# Phase 3.1 — Laboratory Catalogue Status and Gate Evidence

**Status:** **ENGINEERING COMPLETE — automated execution gates are green. Independent QA, Clinical UAT, and named human sign-off remain outstanding.**

## Scope (LAB-001, catalogue slice only)

- `lab_tests`, `lab_profiles`, `lab_parameters`, `lab_profile_items`, `lab_catalogue_imports`, `reference_ranges` (age/sex effective-dated).
- LOINC coding (`^[0-9]{5}-[0-9]$`); service-catalogue-linked authoritative pricing via `service_id`.
- Staged catalogue import with department-head sign-off by a different user than the stager, non-blank `approval_note`; optimistic locking; effective-dated range closing transactionally.
- No orders, samples, results, or reports (Phase 3.2+).

## Implemented

- Migration `0019_lab_catalogue` applied cleanly to `ehospital`, `ehospital_test`, `ehospital_ci_sim`.
- LIS module `apps/api/src/ehospital/modules/lis/` (domain, ports, application, infrastructure, API) registered in `main.py` with 15 routes under `/api/v1/lab`.
- RBAC: `lab:catalogue_read`, `lab:catalogue_manage`, `lab:catalogue_approve`.
- OpenAPI contract regenerated and consistent (`scripts/check_openapi.py`).
- Seed updated: lab department with `head_user_id = USER_ADMIN`; lab permissions granted to `demo_admin`/`demo_doctor`.

## Automated evidence

- Full pytest: **508 passed, 1 skipped** against PostgreSQL `ehospital_test`.
- Domain unit tests: **11 passed**.
- PostgreSQL integration tests: **11 passed** (tenant scoping, CRUD, profiles/parameters, effective-dated ranges, LOINC validation, RBAC denial/audit, full catalogue flow, staged import separation of duties, atomic apply/reject).
- `ruff check` and `mypy --strict` on `modules/lis/`: clean.
- RBAC matrix: **95 passed** (15 lab routes mapped).

## Outstanding gates

- Independent QA final verdict.
- Partial Clinical UAT and named human/domain-owner approval.
