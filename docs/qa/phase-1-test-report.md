# Phase 1 — QA / Test and Security Report

**Status:** **PENDING / NOT CLOSED** — all executable gates, performance evidence, the required browser journey, and Git-backed commits are green; named domain-owner approvals and human demo/security sign-off are still required before the Phase 1 gate can close.

**Scope:** R1 Phase 1 sub-phases 1.1–1.7, with emphasis on Patient & Reception and gate hardening.

All test data used locally is synthetic. Final backend evidence was executed against a freshly recreated, migrated database `ehospital_test`; the patient-search benchmark ran in a dedicated migrated database `ehospital_perf`. Named approvals and human demo/security sign-off remain outstanding.

## 1. QA verdict

The executable backend, PostgreSQL integration, RBAC, branch/tenant isolation, patient-search performance, complete browser journey, frontend, static, dependency, and independent-review remediation gates are green. The overall Phase 1 gate is **NOT CLOSED** because named domain-owner approvals and the human demo/security review sign-off are still outstanding.

There are **no open Critical or High findings** in the independent security/QA reviews. An advisory independent review pass (AI-assisted; **not** the required human reviewer) returned **APPROVE WITH CONDITIONS**; its Medium findings M1–M5 were remediated or explicitly documented as scope limitations, and remaining Low findings are recorded in §6.

The overall Phase 1 gate remains **PENDING HUMAN SIGN-OFF** because:
1. The delivery plan requires a human demo and security review before the phase can be closed (see `docs/approvals/phase-1-approvals.md`).
2. Named domain-owner approvals for identity/security, organization/admin, patient/reception, and audit/security have not been provided.
3. RBAC-003 is honestly **PARTIAL**: per-patient care-relationship gating of full-record read endpoints is a documented Phase 1 scope limitation (§7) that requires explicit human acceptance.
4. Hosted CI/PR-isolation results were not executed in this local session; commit and clean-tree evidence is in the real Git repository (`origin/main`).

## 2. Executed backend evidence

| Gate | Result |
| --- | --- |
| Full pytest suite against `ehospital_test` after `alembic upgrade head` | **413 passed, 1 intentionally skipped, 37 warnings** |
| `ruff check apps/api/src apps/api/tests apps/api/migrations` | Passed |
| `ruff format --check apps/api/src apps/api/tests apps/api/migrations` | Passed; 176 files formatted |
| `mypy --strict ... apps/api/src/ehospital` | Passed; 113 source files, no issues |
| Import-linter | Passed; 3 contracts kept, 0 broken (53 files, 99 dependencies) |
| Bandit | Passed; exit 0 (B608 nosec annotations reviewed for the static SQL column list) |
| OpenAPI consistency | Passed: `OpenAPI contract is consistent` |
| `pip-audit` | Passed; no known vulnerabilities (local `ehospital-api` is not published on PyPI) |
| Migration `0008` downgrade/upgrade | Verified on `ehospital_perf`: `0007 → 0008` upgrade, downgrade to `0007`, re-upgrade to `0008` |

### Backend behavior covered

- Executable RBAC matrix maps all **65** `/api/v1` routes and asserts route coverage.
- Protected routes reject anonymous requests with 401.
- Permission denials return 403 and append `access:denied` audit events.
- Patient reads and writes reject cross-hospital and cross-branch object access as `NOT_FOUND`.
- Forged client branch identifiers are rejected.
- Hostile registration input is rejected without echoing the hostile value.
- Patient timeline entries are derived from the audit trail and contain no PHI.
- Patient search resolves identifier aliases inside the caller's hospital/branch scope; the integration test `test_search_resolves_patient_identifier_alias_inside_tenant` covers the `UNION` alias branch.
- User-supplied LIKE wildcards (`%`, `_`) are escaped with `ESCAPE '!'` in both patient search and duplicate queries; `test_search_treats_like_wildcards_as_literal_characters` proves `%`/`_` match literally instead of scanning or matching every row.
- Stale-snapshot updates are rejected: `PgPatientRepository.save()` raises `ConflictError` when the optimistic-lock `UPDATE` affects `rowcount != 1`; `test_stale_snapshot_save_conflicts_instead_of_silent_lost_update` proves the first writer wins and the stale writer conflicts.
- Migration `0008` adds `ck_roles_code_format CHECK (code ~ '^[a-z_]+$')` on `ehospital.roles`; `test_role_code_format_constraint_rejects_invalid_reference_data` proves invalid role codes cannot be inserted to break login role resolution.
- Deceased status and the domain-level `ensure_accepts_new_care()` guard are tested.
- Audit reason input is sanitized and bounded; the hash-chain canonical payload matches the DB digest.
- Merge and role assignment controls require the documented dual-permission combinations.

## 3. PostgreSQL integration evidence

`ehospital_test` was migrated to head (`0008`) with the full Alembic chain before running pytest (integration fixtures upgrade to `head`). Result: **413 passed, 1 skipped, 37 warnings**. The only skip was the PostgreSQL-only identity BDD audit-mutation scenario; all four integration modules (`test_kernel_postgres.py`, `test_identity_postgres.py`, `test_organization_postgres.py`, `test_patient_postgres.py`) ran against the migrated database. These checks include migration-backed behavior, database audit append-only triggers, TRUNCATE protection, PostgreSQL hash-chain verification, the `0007` trigram/btree search indexes, and the `0008` role-code CHECK constraint.

The benchmark database `ehospital_perf` was also created from scratch and migrated `0001` → `0007` for the recorded benchmark, then upgraded `0007` → `0008`, downgraded back to `0007`, and re-upgraded to `0008` to verify both directions of migration `0008`. The benchmark result in §4 is the previously recorded run; the benchmark script and report were not modified or re-run during remediation.

## 4. Patient-search performance evidence

**Verdict: PASS.** Full evidence is recorded in `docs/qa/phase-1-patient-search-performance.md` and is reproducible with `scripts/performance/phase1_patient_search_benchmark.py`:

- Dataset: **1,825,000 synthetic patient rows** (500 OPD patients/day × 365 days × 10 years) plus 100 synthetic MRN-alias rows, on the migrated PostgreSQL 15.20 schema in `ehospital_perf`.
- Method: 30 measured executions per query case after one warm-up and `ANALYZE`; timings include execution and result fetching.
- Worst-case p95: **327.09 ms** (full-name exact fragment), well within the ≤ 2,000 ms budget. Other cases: 10-digit fragment p95 92.45 ms, father-name p95 122.54 ms, 4-digit broad p95 12.36 ms, alias-only p95 5.48 ms, no-match p95 2.79 ms.
- Correctness: every warm-up and measured execution returned the expected rows, including an alias-only match and a zero-row hostile input.
- Plan/indexes: migration `0007_search_indexes.sql` adds trigram GIN indexes on `patients.full_name`, `patients.mrn`, `patients.father_name`, `patient_identifiers.mrn`, plus btree `ix_patients_mobile_last4 (hospital_id, mobile_last4)`. `PgPatientRepository.search()` splits the alias branch with `UNION` so PostgreSQL uses bitmap index scans rather than a full-table filter scan.
- Residual Low notes (not changed during remediation): the benchmark embeds its query SQL separately from `PgPatientRepository` (same predicates, copied rather than shared), measures one branch/tenant, and does not include a hostile-wildcard case; its regression value is therefore indicative, not a structural guarantee. Migration `0007` builds its indexes non-concurrently, which is acceptable for a fresh database but a production rollout should use `CREATE INDEX CONCURRENTLY` or a maintenance window.

## 5. Executed frontend evidence

| Gate | Result |
| --- | --- |
| `pnpm typecheck` | Passed |
| `pnpm lint` | Passed |
| Vitest | **13 files, 70 tests passed** |
| `pnpm build` | Passed |
| Playwright E2E | **5 passed** |
| `pnpm audit --audit-level=moderate` | Passed: no known vulnerabilities |

The Playwright suite includes the required `@journey` scenario:
login → role-filtered shell → patient registration → duplicate warning → patient timeline
(with a populated `patient:register` timeline entry visible on the profile screen). Browser
setup used `E2E_CHROMIUM_PATH='C:/Program Files/Google/Chrome/Application/chrome.exe'` with a
deterministic single worker.

**E2E honesty qualification:** the Playwright scenarios run against a browser-side stubbed API
(`page.route`). The registration stub now records the `patient:register` timeline entry only when
the browser actually POSTs the registration form (it is no longer pre-pushed by a test step), so
the UI behaviour is driven by the browser's request; the stubbed server responses are still not
the real backend. The real server chain (registration → audit → timeline, duplicate 409, RBAC,
tenant scoping) is covered by the API and PostgreSQL integration tests in §2–§3. The timeline UI
also has new Vitest cases for populated entries and the safe error state.

The frontend uses the generated `ApiClient`; no hand-written endpoint types were introduced. The
mandatory light/dark/system theme toggle remains covered by the frontend implementation and tests.

## 6. Independent review outcomes

- Independent security review: **no open Critical or High findings**. Previously identified
  Medium/Low findings were remediated or documented with explicit scope.
- Independent QA review of earlier Phase 1 work identified Critical/High/Medium gaps. The relevant
  patient, RBAC, IDOR, hostile-input, timeline, audit, BDD, and traceability gaps were addressed
  with implementation changes and regression tests. No Critical or High item remains open.
- **Advisory independent review pass (AI-assisted subagent; advisory only, does not replace the required human demo/security reviewer): APPROVE WITH CONDITIONS.**
  - M1 (E2E test injected the timeline entry in test code): fixed — the stubbed registration route
    emits the timeline entry on POST and the step no longer injects it; E2E limits are qualified
    in §5.
  - M2 (optimistic-lock `UPDATE` ignored affected row count): fixed — `save()` raises
    `ConflictError` when `rowcount != 1`, with PostgreSQL integration test.
  - M3 (`q=%` LIKE wildcard abuse): fixed — LIKE metacharacters escaped with `ESCAPE '!'` in
    search and duplicate queries, with PostgreSQL integration test.
  - M4 (break-glass/care-relationship not gating reads): documented as an explicit Phase 1 scope
    limitation (§7) and RBAC-003 traceability marked `PARTIAL`; authorization behaviour was not
    changed unilaterally and requires human acceptance.
  - M5 (login 500 on malformed role codes seen in a stale local log): fixed — migration `0008`
    CHECK constraint on `ehospital.roles.code` plus integration test; stale gitignored
    `api-human-test.log`/`web-human-test.log` deleted.
  - Remaining Low findings acknowledged, not silently fixed: L1 stale traceability rows (fixed in
    this remediation); L2 RBAC denial test asserts a subset of denial cases rather than an
    exhaustive per-role matrix; L3 timeline populated/error unit tests (fixed); L4 benchmark SQL
    duplicated/single-branch/no wildcard case; L5 non-concurrent index build in migration `0007`;
    L6 stale local logs (deleted); L7 search `total = len(items)` reports page size rather than a
    global count and the timeline endpoint is uncapped.
- The route-level matrix and executable denial test are recorded in
  `docs/security/phase-1-rbac-matrix.md`.

## 7. Explicit scope limitations

### REC-007 deceased-patient guard
`Patient.ensure_accepts_new_care()` is a domain-level guard and is tested. Phase 1 has no
appointment or order services, so the guard is not wired into downstream care workflows yet.
That integration is out of scope and is not claimed as complete.

### Break-glass and care-relationship read gating (RBAC-003)
`PatientAccessService` implements care-relationship checks, reasoned time-limited break-glass
windows (1–60 minutes), and audit. In Phase 1 it is invoked by the
`POST /api/v1/patients/{patient_id}/break-glass` route only. Patient read endpoints (`GET
/api/v1/patients/search`, `/patients/{id}`, `/duplicates`, `/timeline`) are gated by
`patient:read` plus hospital/branch scoping, **not** by a per-patient care-relationship check.
RBAC-003 is therefore recorded as `PARTIAL` in the traceability matrix; restricting full-record
reads to patients under the doctor's care is a documented Phase 1 scope limitation that requires
explicit human acceptance before gate closure.

### Browser E2E uses a stubbed API
The Playwright journey runs against `page.route` stubs (see §5). It proves the browser flow and
UI conditions, while the real server chain is proven by the API and PostgreSQL integration tests.
This is a qualification of scope, not a claim of full-stack browser testing.

### Segregation of duties
Phase 1 enforces dual permissions: the same authenticated actor must hold both required permission
codes for patient merge and role assignment/removal. This is **not** a two-distinct-human
maker/checker approval workflow. A distinct approver workflow is a future control requiring a
separate signed decision.

## 8. Mandatory evidence status

| Requirement | Current state | Evidence / remaining closure action |
| --- | --- | --- |
| Patient-search performance (QA plan) | **PASS** | `docs/qa/phase-1-patient-search-performance.md` — 1,825,000 synthetic rows, worst-case p95 327.09 ms against the ≤ 2,000 ms threshold, correctness checks passed. |
| Required Phase 1 E2E journey | **PASS (stubbed API)** | Playwright `@journey` scenario: login → role-filtered shell → patient registration → duplicate warning → populated patient timeline; **5 browser scenarios passed** against Playwright-stubbed API routes; the real server chain is proven by API/PostgreSQL integration tests. |
| RBAC-003 care-relationship read gating | **PARTIAL — scope limitation** | Break-glass endpoint is permission/reason/time-limit/audit enforced; per-patient care-relationship gating of `GET /patients/*` reads is not enforced in Phase 1. Requires explicit human acceptance. |
| Domain-owner approvals | **OPEN** | Named approvals for identity/security, organization/admin, reception/patient, and audit/security feature groups, or explicit approved exceptions. Record in `docs/approvals/phase-1-approvals.md`; no approvals fabricated. |
| Human demo/security review | **OPEN** | Human reviewer name, date, reviewed revision, demo evidence, and security-review result recorded in `docs/approvals/phase-1-approvals.md`. |
| Git-backed evidence | **PARTIAL** | Real repository `https://github.com/Romankhanfx01/E-HOSPITALS-.git`; baseline `c8c71c5` plus per-file Phase 1 closure and remediation commits on `origin/main` with a clean working tree. Hosted CI/PR-isolation run not executed in this local session. |

## 9. Sign-off checklist

- [x] Synthetic-only local test data.
- [x] Backend unit/API/BDD gates executed and green, with skips reported honestly.
- [x] Frontend typecheck, lint, unit tests, build, E2E, and audit executed and green.
- [x] RBAC route matrix green for all 65 `/api/v1` routes.
- [x] Cross-branch/cross-hospital IDOR checks green.
- [x] No open Critical/High findings in independent reviews.
- [x] Independent review Medium findings M1–M5 remediated or documented as scope limitations; residual Low findings recorded in §6.
- [x] Run the PostgreSQL-dependent suite against real PostgreSQL: **413 passed, 1 intentionally skipped, 37 warnings**.
- [x] Patient-search performance evidence at the required synthetic scale: **PASS** (worst-case p95 327.09 ms at 1,825,000 rows).
- [x] Required login → role shell → registration → duplicate warning → timeline E2E journey: **passed**.
- [x] Per-file Phase 1 closure commits created and pushed to `origin/main`.
- [ ] Named domain-owner approvals.
- [ ] Explicit human acceptance of documented scope limitations (REC-007 domain-only guard; dual-permission not two-distinct-human; RBAC-003 read gating; stubbed-API browser E2E qualification; residual Low findings).
- [ ] Human demo and security-review sign-off.
- [ ] Hosted CI/PR-isolation result (not claimed from this local session).
