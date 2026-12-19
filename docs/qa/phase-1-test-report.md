# Phase 1 — QA / Test and Security Report

**Status:** **PENDING / NOT CLOSED**; evidence reconciliation is in progress and human sign-off is required before the Phase 1 gate can close.

**Scope:** R1 Phase 1 sub-phases 1.1–1.7, with emphasis on Patient & Reception and gate hardening.
All test data used locally is synthetic. The latest backend evidence run was executed against the dedicated clean migrated database `ehospital_test`; performance, required journey, named approvals, and human demo evidence remain outstanding.

## 1. QA verdict

The executable backend, RBAC, branch/tenant isolation, frontend, static, dependency, and independent-review remediation gates are green where evidence is recorded. The overall Phase 1 gate is **NOT CLOSED** because mandatory performance, required journey, named approval, demo/security review, and repository-backed evidence are still outstanding.
There are **no open Critical or High findings** in the independent security/QA reviews.

The overall Phase 1 gate remains **PENDING HUMAN SIGN-OFF** because:

1. The delivery plan requires a human demo and security review before the phase can be closed.
2. `D:\Projects\ERP Hospital` is not a Git repository in this workspace; branch-isolation and
   per-file commit evidence cannot be generated here.
3. The demo and final approval still require a human reviewer.

## 2. Executed backend evidence

| Gate | Result |
| --- | --- |
| Full pytest suite against `ehospital_test` after `alembic upgrade head` | **409 passed, 1 intentionally skipped, 37 warnings** in 107.11s |
| Focused patient/audit/RBAC/BDD suites | **91 passed, 1 skipped** |
| `ruff check src tests` | Passed |
| `ruff format --check src tests` | Passed; 167 files formatted |
| `mypy src` | Passed; 113 source files, no issues |
| Import-linter | Passed; 3 contracts kept, 0 broken |
| Bandit | Passed; exit 0 |
| OpenAPI consistency | Passed: `OpenAPI contract is consistent` |
| `pip-audit` | Passed; no known vulnerabilities (local `ehospital-api` is not published on PyPI) |

### Backend behavior covered

- Executable RBAC matrix maps all **65** `/api/v1` routes and asserts route coverage.
- Protected routes reject anonymous requests with 401.
- Permission denials return 403 and append `access:denied` audit events.
- Patient reads and writes reject cross-hospital and cross-branch object access as `NOT_FOUND`.
- Forged client branch identifiers are rejected.
- Hostile registration input is rejected without echoing the hostile value.
- Patient timeline entries are derived from the audit trail and contain no PHI.
- Alias resolution is hospital-scoped.
- Deceased status and the domain-level `ensure_accepts_new_care()` guard are tested.
- Audit reason input is sanitized and bounded; the hash-chain canonical payload matches the DB digest.
- Merge and role assignment controls require the documented dual-permission combinations.

## 3. PostgreSQL integration evidence

The latest run used `EHOSPITAL_DATABASE_URL=postgresql+psycopg://ehospital:ehospital@localhost:5432/ehospital_test` and ran `alembic -c apps/api/alembic.ini upgrade head` before pytest. Result: **409 passed, 1 skipped, 37 warnings**. The only skip was the PostgreSQL-only identity BDD audit-mutation scenario; the integration modules ran against the migrated database. These checks include migration-backed behavior, database audit append-only triggers, TRUNCATE protection, and PostgreSQL hash-chain verification.

## 4. Executed frontend evidence

| Gate | Result |
| --- | --- |
| `pnpm typecheck` | Passed |
| `pnpm lint` | Passed |
| Vitest | **13 files, 67 tests passed** |
| `pnpm build` | Passed |
| Playwright E2E | **4 passed** |
| `pnpm audit --audit-level=moderate` | Passed: no known vulnerabilities |

The frontend uses the generated `ApiClient`; no hand-written endpoint types were introduced. The
mandatory light/dark/system theme toggle remains covered by the frontend implementation and tests.

## 5. Independent review outcomes

- Independent security review: **no open Critical or High findings**. Previously identified
  Medium/Low findings were remediated or documented with explicit scope.
- Independent QA review of earlier Phase 1 work identified Critical/High/Medium gaps. The relevant
  patient, RBAC, IDOR, hostile-input, timeline, audit, BDD, and traceability gaps were addressed
  with implementation changes and regression tests. No Critical or High item remains open.
- The route-level matrix and executable denial test are recorded in
  `docs/security/phase-1-rbac-matrix.md`.

## 6. Explicit scope limitations

### REC-007 deceased-patient guard

`Patient.ensure_accepts_new_care()` is a domain-level guard and is tested. Phase 1 has no
appointment or order services, so the guard is not wired into downstream care workflows yet.
That integration is out of scope and is not claimed as complete.

### Segregation of duties

Phase 1 enforces dual permissions: the same authenticated actor must hold both required permission
codes for patient merge and role assignment/removal. This is **not** a two-distinct-human
maker/checker approval workflow. A distinct approver workflow is a future control requiring a
separate signed decision.

## 7. Mandatory evidence still outstanding

| Requirement | Current state | Closure evidence required |
| --- | --- | --- |
| Patient-search performance (QA plan) | **OPEN** | Reproducible synthetic dataset at the documented 10-year retention scale; endpoint/query benchmark with p50/p95, query plan/index evidence, and pass against ≤ 2 seconds. |
| Required Phase 1 E2E journey | **OPEN** | Executed Playwright journey proving login → role-filtered shell → patient registration → duplicate warning → patient timeline. The current feature files do not assert the full journey. |
| Domain-owner approvals | **OPEN** | Named approvals for identity/security, organization/admin, reception/patient, and audit/security feature groups, or explicit approved exceptions. |
| Human demo/security review | **OPEN** | Human reviewer name, date, reviewed revision, demo evidence, and security-review result. |
| Git-backed evidence | **BLOCKED IN THIS WORKSPACE** | Commit SHA, clean status, branch/PR isolation, and CI result from the actual Git repository. |

## 8. Sign-off checklist

- [x] Synthetic-only local test data.
- [x] Backend unit/API/BDD gates executed and green, with skips reported honestly.
- [x] Frontend typecheck, lint, unit tests, build, E2E, and audit executed and green.
- [x] RBAC route matrix green for all 65 `/api/v1` routes.
- [x] Cross-branch/cross-hospital IDOR checks green.
- [x] No open Critical/High findings in independent reviews.
- [x] Run the PostgreSQL-dependent suite against real PostgreSQL: **409 passed, 1 intentionally skipped, 37 warnings**.
- [ ] Patient-search performance evidence at the required synthetic scale.
- [ ] Required login → role shell → registration → duplicate warning → timeline E2E journey.
- [ ] Named domain-owner approvals.
- [ ] Human demo and Phase 1 sign-off.
- [ ] Produce repository-backed commit and branch-isolation evidence in the actual Git repo.
