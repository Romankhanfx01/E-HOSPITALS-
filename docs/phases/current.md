# Current Phase

**Phase:** 2 — OPD Vertical Slices (Phase 3 engineering complete; Phase 4 spec draft only)
**Status:** **IN PROGRESS** — OPD vertical slices are implemented; live PostgreSQL, CI and browser/axe gates pass (`main` at `2c0480a`, PRs #12 and #13 merged). Phase 3 (LAB-001 through LAB-010, slices 3.1–3.7) engineering is complete. Phase 4 (Pharmacy) docs-first spec pack is drafted in `docs/phases/phase-4-*.md` — **no Phase 4 implementation**. Independent QA, partial Clinical UAT, and named human sign-off remain outstanding before Phase 2 and Phase 3 closure.
**Evidence:** `docs/phases/phase-1-status.md`, `docs/approvals/phase-1-approvals.md`, `docs/phases/phase-2-status.md`, `docs/qa/phase-2-test-report.md`, `docs/phases/phase-3-status.md`, `docs/qa/phase-3-test-report.md`, `docs/approvals/phase-2-approvals.md`, `docs/approvals/phase-3-approvals.md`, `docs/adr/008-opd-registration-expiry-policy.md`, `docs/adr/009-opd-queue-policy.md`, `docs/adr/010-opd-interaction-provider.md`

Phase 3 (Laboratory) — engineering complete, human gates pending:
- Slices 3.1–3.7 (LAB-001 through LAB-010): migrations 0019–0025, 21 lab permissions, OpenAPI regenerated, RBAC matrix updated.
- Latest full pytest suite at head `0025`: **561 passed, 1 skipped**; RBAC matrix 132 passed; mypy --strict 217 files clean; ruff/bandit clean. (The `560 passed, 1 skipped` figure in the Phase 3 QA report is the earlier PR #7 recorded run.)
- Pending: independent QA final verdict; Clinical UAT UAT-01…UAT-15 with named clinician; named human sign-off in `docs/approvals/phase-3-approvals.md`.

Phase 2 is limited to the OPD scope in EHP-PHASE-001 §6. Implemented vertical slices are schedules/appointments, visits/queue, consultation, medicine catalogue, prescriptions/safety, and order composer. Evidence and gate status are tracked in `docs/phases/phase-2-status.md` and `docs/qa/phase-2-test-report.md`. PR #12 (`5e01739`) fixed nullable `DoctorResponse.credential_expiry`, the synthetic seed, OpenAPI drift, and collapsed-sidebar `aria-label`; Playwright MCP live E2E **12/12 passed** and axe-core **0 violations** at 1280×720 and 1047×467; CI 3/3 SUCCESS on both PR #12 and `main`. Pending: independent QA final verdict, partial Clinical UAT (`docs/qa/phase-2-clinical-uat.md`), and named human sign-off (`docs/approvals/phase-2-approvals.md`).

Phase 4 (Pharmacy) — **spec draft only, not approved for implementation:**
- `docs/phases/phase-4-status.md`, `phase-4-srs.md`, `phase-4-design.md`, `phase-4-bdd-tdd.md`, `phase-4-tbd10-decision-pack.md` drafted from SRS/PRD/SAD/ERD/UI-UX/QA, ADR-006, ADR-007 and current `main`.
- Human decisions still required: TBD-10 generic substitution policy, plus explicit Phase 4 implementation go-ahead. Phase 2 and Phase 3 closure gates remain human-owned and unchanged.

*Historical sub-phase sections below preserve their as-of evidence and are not rewritten to later totals.*

## Completed

### Phase 0 — Discovery & Decisions
- [x] All 12 documents read; decisions recorded (TBD-01/03/06, ADR-004..007, Stack v1.1).
- [x] Index, open questions, traceability matrix, QA readiness, 13 BDD skeletons, gate report.

### Sub-phase 1.1 — Repo & tooling
- [x] Monorepo, lockfiles, quality tools, CI, Compose, health endpoints, Alembic baseline, OpenAPI.
- [x] Independent review findings (2 High, 3 Medium, 1 Low) all fixed.

### Sub-phase 1.2 — Platform kernel
- [x] IDs, money, time, errors, pagination, correlation, DB/UoW, outbox + publisher,
      audit writer, idempotency, permissions, JSON logging; migration `0002`.
- [x] Review findings fixed (UUID validation, atomic idempotency, Karachi date, log context,
      publisher crash-safety).

### Sub-phase 1.3 — Identity & Access (QA review → reworked)
- [x] Domain, application, infrastructure, API for auth/users/roles/permissions; migration `0003`.
- [x] Independent QA review: 2 Critical, 8 High, 7 Medium, 2 Low — all Critical/High/Medium fixed.
- [x] Unit, BDD, API and PostgreSQL integration test suites (CI).

### Sub-phase 1.4 — Organization & Admin
- [x] Hospital settings/versioning, branches, departments, staff, doctors, service catalogue/prices.
- [x] API `/api/v1/organization/*`; migration `0004`; matrix ADM-001..004 green.

### Sub-phase 1.5 — Frontend shell
- [x] Generated typed `ApiClient`; no hand-written endpoint types; all requests via one client.
- [x] Auth guard, role-filtered nav, patient banner, mandatory light/dark/system theme toggle.
- [x] Vitest and Playwright E2E (incl. axe WCAG scan) green.

### Sub-phase 1.6 — Patient & Reception
- [x] Migration `0005` evolves baseline tables (no `CREATE TABLE IF NOT EXISTS` no-op) and adds
      MRN sequences, identifier aliases, care relationships, `patient:emergency`/`patient:break_glass`.
- [x] REC-001..008: registration with unique MRN, duplicate warning + dual-approval merge,
      branch/tenant-scoped search and profile, temporary emergency patients, minor guardian
      guard, consent flags, deceased status with `ensure_accepts_new_care()` guard, audit-derived
      timeline, versioned PHI-free outbox events.
- [x] Client-supplied `branch_id` must equal the actor's active branch; cross-branch objects return NOT_FOUND.
- [x] OpenAPI + generated client + `ApiClient` methods for deceased/timeline.
- [x] Tests: the intermediate post-1.6 snapshot was **295 passed / 31 skipped**; the
      consolidated final Phase 1 result is **413 passed / 1 intentionally skipped / 37 warnings**
      against migrated PostgreSQL `ehospital_test` at revision `0008`.
- [x] Patient profile timeline UI uses the generated client; Playwright `@journey` scenario covers
      login → role-filtered shell → patient registration → duplicate warning → populated timeline.

### Sub-phase 1.7 — Gate hardening
- [x] Migration `0006`: audit `prev_hash`/`row_hash` hash chain, DB-side `verify_audit_chain()`,
      TRUNCATE guard in addition to the 0002 UPDATE/DELETE guard (AUD-002).
- [x] Executable RBAC matrix: all **65** `/api/v1` routes mapped to server-side permissions;
      anonymous 401, denial 403 + `access:denied` audit, segregation of duties verified.
- [x] Cross-tenant/cross-branch IDOR negative tests, hostile input tests, audit-entry tests.
- [x] Deterministic synthetic demo seed (`scripts/seed/phase1_demo_seed.py`), synthetic-only.
- [x] Traceability matrix REC-001..008, AUD-002, ADM/AUTH rows, and RBAC-001..004 updated with
      concrete test references; RBAC-003 is **PARTIAL** (documented scope limitation).
- [x] Migration `0007`: trigram GIN indexes for patient/alias partial search plus
      `(hospital_id, mobile_last4)` btree; `PgPatientRepository.search()` uses `UNION` for the
      alias branch. Reproducible synthetic benchmark in `ehospital_perf` at **1,825,000 rows**:
      **PASS**, worst p95 **327.09 ms** vs ≤ 2,000 ms (`docs/qa/phase-1-patient-search-performance.md`).
- [x] Final gates: pytest **413 passed / 1 intentionally skipped / 37 warnings** against migrated
      PostgreSQL `ehospital_test` at revision `0008`, ruff check + format (176 files), mypy
      strict (113 files), import-linter (3 kept), bandit, OpenAPI consistency, TypeScript,
      ESLint, Vitest **13 files / 70 tests**, build, E2E **5 passed**, and dependency audits
      (`pip-audit`, `pnpm audit`) green.
- [x] Independent security review has no open Critical/High findings; QA/security evidence is
      consolidated in `docs/qa/phase-1-test-report.md`.
- [x] Advisory independent review pass (AI-assisted; not human sign-off) returned **APPROVE
      WITH CONDITIONS**; M1–M5 remediated or documented: E2E stub emits timeline entry on
      registration POST, optimistic-lock `ConflictError` on `rowcount != 1`, LIKE wildcard
      escaping (`ESCAPE '!'`), break-glass/read-gating scope limitation, migration `0008`
      role-code CHECK constraint; stale local logs deleted.

## Gate limitations (reported honestly)

- One in-memory BDD scenario remains intentionally skipped because PostgreSQL trigger behavior
  is verified by the live integration suite. The skip is documented and not counted as a pass.
- REC-007 is currently a domain-level deceased-patient guard; no appointment/order services exist
  in Phase 1 to wire it into downstream workflows.
- Segregation of duties is dual-permission enforcement, not a two-distinct-human maker/checker flow.
- RBAC-003 is **PARTIAL**: per-patient care-relationship gating is enforced on the break-glass
  endpoint only; `GET /patients/*` reads require `patient:read` plus hospital/branch scoping.
  Explicit human acceptance is required before gate closure.
- The browser E2E journey runs against Playwright-stubbed API routes; the real server chain is
  proven by API and PostgreSQL integration tests. Residual Low review findings are recorded in
  `docs/qa/phase-1-test-report.md` §6.
- Per-file commits are pushed to the real repository
  `https://github.com/Romankhanfx01/E-HOSPITALS-.git` (`origin/main`, baseline `c8c71c5` plus
  Phase 1 closure commits) with a clean working tree; hosted CI/PR-isolation results are not
  claimed from this local session.
- Named domain-owner approvals and human demo/security sign-off remain required before the
  Phase 1 gate is closed; record them in `docs/approvals/phase-1-approvals.md`.

*Update at the start and end of each sub-phase.*
