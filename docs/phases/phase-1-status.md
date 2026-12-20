# Phase 1 — Status and Gate Evidence

Exit gate (EHP-PHASE-001 §5): **demo + security review** — RBAC matrix green, branch
isolation green, no Critical/High findings. Implementation, local gates, performance evidence,
and the required browser journey are complete; named domain-owner approvals and human sign-off
remain pending. Live PostgreSQL evidence is recorded against `ehospital_test` and `ehospital_perf`;
Phase 1 commits are pushed to `origin/main`.

## Sub-phase 1.1 — Repo & tooling: DONE

| Deliverable | Evidence |
| --- | --- |
| Monorepo layout | `apps/api`, `apps/web`, `packages/api-contract`, `infra`, `scripts`, `docs`, `source-docs` |
| Backend tooling | `apps/api/pyproject.toml`; `uv.lock` (123 packages resolved, exact versions pinned) |
| Frontend tooling | `apps/web/package.json`; `pnpm-lock.yaml`; `pnpm-workspace.yaml` (esbuild build approval, uuid override) |
| Quality tools | ruff, mypy --strict, import-linter contracts, pytest + pytest-bdd, schemathesis, bandit, pip-audit, ESLint + jsx-a11y, Prettier, Vitest, Playwright + axe |
| Automation | `Makefile`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml` |
| Infrastructure | `infra/compose/docker-compose.yml`, `infra/docker/Dockerfile.api`, `infra/nginx/nginx.conf`, `infra/prometheus/prometheus.yml` |
| Health endpoints | `GET /health/live`, `GET /health/ready` in `apps/api/src/ehospital/main.py` |
| Alembic baseline | `apps/api/migrations/0001_baseline.py` + verbatim `baseline.sql` |
| API contract | `packages/api-contract/openapi.json` generated from code; drift check script |
| Requirements | No R1 requirement IDs implemented in 1.1 (ARCH/NFR tooling only) |

## Commands actually run and results

| Command | Result |
| --- | --- |
| `uv lock --project apps/api` | Resolved 123 packages |
| `uv sync --project apps/api --frozen` | exit 0 |
| `pnpm --dir apps/web install --frozen-lockfile` | exit 0 |
| `ruff check apps/api/src apps/api/tests apps/api/migrations` | All checks passed |
| `ruff format --check ...` | 11 files already formatted |
| `mypy --strict apps/api/src/ehospital` | Success: no issues found in 8 source files |
| `lint-imports apps/api/importlinter.ini` | Contracts: 3 kept, 0 broken |
| `pytest -q` | 1 passed, 1 warning (Starlette/httpx deprecation — F-12) |
| `python scripts/export_openapi.py` + `check_openapi.py` | Wrote contract; consistent |
| `alembic upgrade head --sql` | exit 0; baseline SQL rendered |
| `docker compose -f infra/compose/docker-compose.yml config --quiet` | exit 0 |
| `pnpm --dir apps/web typecheck` / `lint` | clean |
| `pnpm --dir apps/web exec vitest run` | 1 test passed |
| `bandit -q -r apps/api/src/ehospital` | exit 0 |
| `pip-audit` | No known vulnerabilities found |
| `pnpm --dir apps/web audit` | No known vulnerabilities found |

`make check` itself could not be executed locally: `make` is not installed on this host.
CI runs the same commands directly, so the gate is equivalent.

## Independent code review (REQUEST_CHANGES → resolved)

An independent reviewer found 2 High, 3 Medium and 1 Low issue. All were fixed and
every gate re-run green:

| Finding | Fix |
| --- | --- |
| High: `pnpm/action-setup@v4` had no version source, so frontend/security jobs would fail at setup | Pinned `version: 11.22.0` on both steps |
| High: CI regenerated OpenAPI immediately before checking it, making drift undetectable | CI now runs only `scripts/check_openapi.py`; `make openapi` remains the explicit regeneration step |
| Medium: mypy ignored `apps/api/pyproject.toml` from repo root | Added `--config-file apps/api/pyproject.toml` to Makefile and CI |
| Medium: Docker `CMD` used `uv run` without `--no-dev`, reinstalling dev dependencies at start | Added `--no-dev --frozen` to the container command |
| Medium: credential defaults in source (`database_url`, MinIO access key), production validator incomplete | Removed defaults; URLs/keys come from env; production validates all three secrets; Compose interpolates with dev-only fallbacks; `alembic.ini` holds a credential-free placeholder |
| Low: mypy override named `otp.*` instead of `pyotp.*` | Corrected to `pyotp.*` |

Re-verified after fixes: ruff, format, mypy strict with config, import-linter (3 kept),
pytest (1 passed), OpenAPI consistency without regeneration, `uv run --no-dev --frozen`,
bandit, pip-audit, Compose config, CI YAML parse, TypeScript, ESLint, Vitest (1 passed),
pnpm audit (no vulnerabilities).

## Findings fixed during the sub-phase

- FastAPI rejected a `Response | dict` return annotation on `/health/ready` → added `response_model=None`.
- import-linter required the `ehospital.modules` package marker → added.
- pnpm 11 ignored build scripts for esbuild → approved in `pnpm-workspace.yaml`.
- Dependency audit found 18 advisories → upgraded Vitest to 4.1.12, zod to 4.6.7, overrode uuid ≥11.1.1; audit now clean.
- Vitest had no test files and hung in watch mode via `pnpm test -- --run` → added a real component test and changed the command to `pnpm exec vitest run`.

## Sub-phase 1.2 — Platform kernel: DONE

| Deliverable | Evidence |
| --- | --- |
| IDs / money / time | `shared/ids.py`, `shared/money.py` (Decimal, ROUND_HALF_UP, never float), `shared/time.py` (UTC → Asia/Karachi, DD-MMM-YYYY) |
| Errors / pagination / correlation | `shared/errors.py` (single envelope), `shared/pagination.py` (max page 100), `shared/correlation.py` (ContextVar) |
| DB session + unit of work | `shared/db.py` (sessionmaker, commit/rollback/close) |
| Outbox | Versioned `EventEnvelope`, `OutboxRepository` port, `PgOutboxRepository` (`FOR UPDATE SKIP LOCKED`), `integration/outbox_publisher.py` with idempotent processed-event recording |
| Audit | `AuditEvent` (reason required for overrides), `PgAuditWriter`, DB trigger forbidding UPDATE/DELETE |
| Idempotency | `validate_key`, `execute_once`, `PgIdempotencyStore` |
| Permissions | `Permission` (`resource:action`), `require_permission` dependency, server-side 403 |
| Logging | structlog JSON with allow-listed context keys only — no PHI |
| Wiring | Correlation middleware and `AppError` handler in `main.py` |
| Migrations | `0002_platform_kernel.py/.sql`: envelope columns, `processed_events`, `idempotency_keys`, audit trigger |

TDD evidence: 12 kernel test modules were written first and produced 12 collection
errors (red); after implementation the suite is green.

Gates after implementation: ruff, format, mypy --strict (24 files), import-linter
(3 contracts kept), **43 passed / 2 skipped**, OpenAPI consistent, bandit, Alembic
offline upgrade to `0002`. The 2 skipped tests are `tests/integration/test_kernel_postgres.py`
— they require a real PostgreSQL; no Docker daemon or local PostgreSQL exists on this
host, so they are for CI (which has a Postgres service). They are reported as not run,
not as passing.

## Sub-phase 1.3 — Identity & Access: DONE (independent QA review → REQUEST_CHANGES → reworked)

| Deliverable | Evidence |
| --- | --- |
| Domain | `domain/`: `User` (+`UserStatus`, `must_change_password`, `record_failed_login()` lock signal), `Role` (per-hospital, non-null `hospital_id`, `is_system_role`), `Department`, value objects (`Email`, `Username`, `PasswordHash` Argon2id, `FailedLoginAttempts`, `Permission`, `RoleName`), `PasswordPolicy`, repository ports |
| Application | `AuthService` (timing-equalised login, generic invalid-credentials for unknown/locked/disabled, audited lockout, atomic refresh rotation + reuse revocation, logout, policy-checked change/reset password with `must_change_password`, unlock, pre-auth `begin_totp_enrollment`, step-up TOTP enroll/disable, mandatory TOTP for `super_admin`/`hospital_admin`, concurrent-session warning), `UserService` (tenant-scoped, `ActingUser`, privileged-grant guards), `RoleAdminService`, `actor.py` (`ActingUser`, `PRIVILEGED_ROLE_CODES`), `errors.py`, `session_policy.py` |
| Infrastructure | PostgreSQL repositories: user, role, user-role (same-hospital guard), permission (`get_by_codes`, catalogue-validated `set_role_permissions`), session (atomic conditional rotation, `touch_session`, reasons), login-history, department (`assign_user_department`) |
| API | `/api/v1/auth/*` (login, refresh, logout, sessions, revoke-all, me, totp enroll/begin, totp enroll, totp disable, change-password), `/api/v1/users/*` (list, create, get, deactivate, unlock, reset-password, login-history), `/api/v1/roles/*` (+ set permissions, assign/revoke user), `/api/v1/permissions`; session re-read + DB roles per request; `require_permissions` audits `access:denied` and commits; `must_change_password` gate; rate limit on login and password endpoints |
| Migration | `0003_identity.py/.sql`: user MFA/branch/full_name/`must_change_password`, `failed_login_attempts` CHECK, per-hospital `roles.hospital_id NOT NULL` + `is_system_role`, `sessions`, `login_history`, `user_departments`, 28-row permission seed; downgrade drops `must_change_password` |
| Platform hardening | `JWT_SECRET_KEY` required in all environments; `main.py` v0.3.1 validation/HTTP error handlers return the single envelope without echoing input; uvicorn runs with `--proxy-headers --forwarded-allow-ips=*` behind nginx |
| Tests | 5 unit modules (auth/user/domain/policy), 6 BDD feature files (in-memory world with real services), **16 HTTP-level API tests** (TestClient + dependency overrides), **6 PostgreSQL integration tests** |

Independent QA review of 1.3 returned **REQUEST_CHANGES: 2 Critical, 8 High, 7 Medium, 2 Low**.
All Critical/High/Medium findings were fixed; Low findings addressed as noted:

| Finding | Fix |
| --- | --- |
| C1 failures rolled back before audit/history/lockout persisted | Routes `session.commit()` before raising; integration test asserts lockout + audit + history persist and that rollback discards counters |
| C2 cross-tenant IDOR | Tenant derived only from `ActingUser`/token; `UserService` scopes by hospital; roles non-null per hospital; cross-tenant mutations → `NotFoundError` (404); API + integration tests |
| H1 empty JWT secret accepted | `jwt_secret_key` required in all environments; `.env.example`, Compose and CI updated |
| H2 privilege escalation via role assignment | Privileged grants require `role:manage`; `super_admin`/`hospital_admin` grants restricted; self-role-change forbidden; API test |
| H3 TOTP enrollment deadlock for privileged users | Pre-auth `POST /auth/totp/enroll/begin` (password verified, rate-limited, audited); step-up required for enroll/disable; disable forbidden for privileged roles; unit + API tests |
| H4 password policy bypass / `must_change_password` | `PasswordPolicy.validate` on change/reset; admin reset sets `must_change_password=True` and revokes sessions; protected endpoints blocked with 403 `PASSWORD_CHANGE_REQUIRED`; API test |
| H5 missing idle/absolute session limits | 30-min idle (validated 10–60) and 12-h absolute expiry enforced on refresh and on every request; config + `.env.example` |
| H6 denials/lockout/reuse/MFA not audited | `AuditWriter` wired into `AuthService`, `UserService`, `RoleAdminService`, `require_permissions`; BDD steps assert service-emitted events |
| H7 user enumeration/timing | Unknown users run a dummy Argon2id verify; locked/disabled return the same `Invalid credentials` as unknown; API test |
| H8 non-atomic refresh rotation | Conditional `UPDATE ... WHERE refresh_token_hash = :old RETURNING` then `SELECT ... FOR UPDATE` to classify reuse; integration test asserts persisted `token_reuse` revocation |
| M1 422 echoed request input / no envelope | `RequestValidationError` + `StarletteHTTPException` handlers return the single envelope with no input echo; API test |
| M2 password endpoints unthrottled | `password_rate_limiter` per client IP on change-password and admin reset |
| M3 unknown permission codes accepted | Catalogue validation before replace in repositories; `ValueError` → 400 `INVALID_PERMISSION`; BDD + API + integration tests |
| M4 stale roles in token | Roles/permissions re-read from DB on every request in `get_current_user`; `touch_session` on use |
| M5 inconsistent system-role model | Roles always per-hospital (`hospital_id` UUID, no nullable/system-role split); `is_system_role` means "built-in; only Super Admin edits" |
| M6 BDD overstates coverage | Self-fulfilling steps replaced with real service/dependency calls; PostgreSQL integration tests added |
| M7 nginx proxy IP | uvicorn `--proxy-headers --forwarded-allow-ips=*` in `Dockerfile.api` |
| L1 `created_at` types | `Department.created_at`/`Role.created_at` are UTC `datetime` |
| L2 commands bypassed in routes | Routes construct commands through the application layer only |

Gates after rework: ruff check + format clean, mypy --strict (**54 files**), import-linter
(3 contracts kept), **165 passed / 11 skipped**, bandit clean, OpenAPI regenerated and
consistent, Alembic offline upgrade to `0003` rendered.
Skips: 3 BDD scenarios (PostgreSQL audit trigger; patient care-relationship and break-glass
window arrive with sub-phase 1.6), 2 kernel + 6 identity PostgreSQL integration tests
(no local PostgreSQL on this host — they run in CI). Not reported as passing.

## Sub-phase 1.4 — Organization & Admin: DONE

| Deliverable | Evidence |
| --- | --- |
| Domain | `modules/organization/domain/`: `Hospital` (+ versioned `HospitalSettings` with validated snapshot), `Branch`, `Department` (OPD days/hours validation, deactivate/reactivate), `Staff` + `Doctor` (CNIC normalization, credential `VALID`/`EXPIRING`/`EXPIRED` boundaries, fee validation), `Service` + `ServicePrice` (Decimal-only, half-open effective interval `[from, to)`, mandatory change reason), repository ports |
| Application | `HospitalAdminService` (profile, versioned settings with optimistic `expected_version` + history, branches, departments incl. delete-only-when-unused), `WorkforceService` (staff CNIC/employee dedupe, doctors, credential alerts), `ServiceCatalogService` (catalogue, effective-dated prices, resolve) — every mutation permission-checked and audited before/after via `ActingUser`; cross-tenant → `NotFoundError` |
| Infrastructure | PostgreSQL repositories: hospital (`settings` JSONB + `hospital_settings_history`, conditional version update), branch, department (`is_in_use` across staff/schedules/visits/tokens), staff (pgcrypto `pgp_sym_encrypt` CNIC + HMAC-SHA256 keyed search hash + last-4 only), doctor, catalogue, prices (`add_replacing_current`, `resolve`), user directory |
| API | `/api/v1/organization/*`: hospital profile/settings/history, branches, departments, staff, doctors (+ `credential-alerts`), services, prices (+ resolve); `organization:read` / `organization:manage` enforced server-side with `access:denied` audit; error mapping 403/404/409/422 on the single envelope; `must_change_password` gate |
| Migration | `0004_organization.py/.sql`: extends hospitals/branches/departments/staff/doctors/service_catalog/service_prices, adds `hospital_settings_history`, `doctor_leaves`, `ux_service_prices_current` partial unique index, `service_prices` window CHECK, indexes; downgrade provided (local dev only) |
| Tests | `tests/unit/test_organization_domain.py` + `test_organization_services.py` (57 tests incl. boundary values), `tests/api/test_organization_api.py` (18 incl. 401/403/IDOR/audit-denial), BDD `organization_admin.feature` (4 scenarios — versioned config, invoice line keeps old price, expiry alert, deactivate-not-delete), `tests/integration/test_organization_postgres.py` (6, CI/PostgreSQL) |
| Contract & docs | OpenAPI regenerated (`/organization/*` paths), module `contracts.py` + `README.md`, matrix rows ADM-001..004 filled |

Notes / deliberate deferrals: doctor credential status is tracked and alerted; whether an
expired registration blocks booking is policy **TBD-05** (before Phase 2) and is not decided
here. Doctor schedule/leave maintenance remains Phase 2.1 (`doctor_leaves` table created for
forward readiness). Settings history rows start at the first change (version 2); v1 is the
baseline default.

Gates after 1.4: ruff check + format clean, mypy --strict clean, import-linter 3 contracts
kept, pytest **244 passed / 17 skipped**, OpenAPI consistent, Alembic offline upgrade to
`0004` rendered. Skips remain the PostgreSQL integration tests (no local PostgreSQL) and the
3 Identity BDD scenarios due in 1.6.

## Sub-phase 1.5 — Frontend shell: DONE

| Deliverable | Evidence |
| --- | --- |
| Typed contract | `packages/api-contract/src/generated/api.d.ts` generated by `openapi-typescript@7.13.0`; single `ApiClient` in `src/shared/api/client.ts` used by every request; refresh rotation notifies token store so retried requests use the rotated access token |
| Session & guard | `AuthProvider` (TanStack Query), `tokens.ts` (session tokens in module memory + `sessionStorage`, never `localStorage`), `PermissionGate`, auth guard with `must_change_password` redirect, generic error envelope handling |
| Shell | `AppShell.tsx` top bar (hospital/branch/department from server), role-filtered nav built from `/auth/me` permissions, global patient search, workspace header, patient identity banner (minimum necessary identifiers + alerts), context panel, footer, sign-out |
| Screens | `LoginScreen` (`@screen AUTH-01`, password + TOTP challenge + enrollment), `ChangePasswordScreen` (`@screen AUTH-01`, forced change), `DashboardScreen` (`@screen DASH-01`, honest empty state), `PendingModuleScreen` for not-yet-built modules; shared UI kit with loading/empty/error/permission states |
| Theme | Mandatory light/dark/system toggle; tokens only in `src/shared/design/tokens.css`; navy `#123b52`, teal `#16718a`, bg `#f4f7fa`, line `#e3eaf0`, ink `#203040`, muted `#718096`, green `#16845b`, amber `#b7791f`; theme stored in `sessionStorage` only; smooth transitions |
| Accessibility | `jsx-a11y` ESLint rules, labelled controls, text-not-colour status, `role=status` with accessible names; Playwright scenario runs axe-core WCAG 2.0/2.1 A+AA scan with zero violations |
| E2E | `playwright-bdd@8.5.1` + `@playwright/test@1.58.2` pinned (1.66 breaks `registerESMLoader`); `e2e/features/identity/auth_login.feature` (`@screen-AUTH-01`); REC scenarios tagged `@skip` until sub-phase 1.6; `E2E_CHROMIUM_PATH` allows a locally installed browser when the pinned revision is unavailable |
| Tests | 45 Vitest tests across 9 files: login (MFA challenge, enrollment, network failure, show/hide password, back), forced change, token store, API client (refresh, corrupt session, safe errors), shell nav/theme/search/sign-out, UI kit |
| Gates | `pnpm typecheck`, `pnpm lint`, `pnpm build`, `pnpm test:coverage` (45 passed; **90.94% statements / 81.48% branches / 93.33% functions / 91.39% lines**), `pnpm exec bddgen`, `pnpm e2e` (**2 passed** incl. axe scan) all green locally |

Frontend coverage exceeds the 80% target on all four metrics. No real patient or staff
data is used anywhere in unit or E2E tests; E2E responses are synthetic browser stubs
and API behaviour is proven separately by pytest integration tests against PostgreSQL.

## Sub-phase 1.6 — Patient & Reception: DONE

| Deliverable | Evidence |
| --- | --- |
| Migration | `0005_patient.sql/.py` rewrites the baseline patient tables with `ALTER`/backfill (branch_id, full_name, gender, deceased_at/source, consent flags, break-glass columns) instead of relying on `CREATE TABLE IF NOT EXISTS` no-ops; adds MRN sequences, `patient_identifiers` aliases and `care_relationships`. |
| Domain | `Patient` with `DECEASED` status, `mark_deceased()` and `ensure_accepts_new_care()` guard for future appointments/orders; CNIC value object masks to last4; immutable demographics bump version. |
| Application | `PatientService` (register, temporary, search, get, update, deceased, timeline, duplicates, dual-approval merge), `ConsentService` (guardian protection), `PatientAccessService` (care relationship + time-limited reasoned break-glass). Server-resolved branch: client-supplied `branch_id` must equal actor's active branch; cross-branch objects return `NOT_FOUND`. |
| Events | `application/services/events.py` emits versioned, PHI-free `patient.registered`, `patient.temporary_registered`, `patient.demographics_updated`, `patient.deceased`, `patient.merged`, `patient.consent_recorded` via the transactional outbox. Timeline is derived from append-only `audit_logs`. |
| API | `POST /`, `/temporary`, `/merge`, `/search`, `GET /{id}`, `PATCH /{id}`, `/{id}/duplicates`, `/{id}/consents`, `/{id}/break-glass`, `/{id}/deceased`, `/{id}/timeline`; permissions checked server-side; flat error envelope. |
| Contract | `openapi.json` regenerated; `api.d.ts` regenerated; `ApiClient.recordPatientDeceased()` and `getPatientTimeline()` added — no hand-written endpoint types in the web app. |
| Tests | New negative cases: cross-branch/tenant read+write IDOR, forged branch registration, deceased repeat/guard, PHI-free outbox, timeline scoping, merge ledger, and tenant-scoped patient search alias resolution (`UNION` query branch); review-remediation regressions for LIKE wildcard escaping (`ESCAPE '!'`), optimistic-lock `ConflictError` on `rowcount != 1`, and role-code format CHECK constraint (`0008`). The latest complete backend suite is **413 passed / 1 intentionally skipped / 37 warnings** against `ehospital_test` at revision `0008`; the one skip is the PostgreSQL-only BDD audit-mutation scenario. |
| Gates | ruff, format (176 files), mypy strict (113 files), import-linter (3 contracts kept), bandit (exit 0), OpenAPI consistency, `pnpm typecheck`, `pnpm lint`, `pnpm exec vitest run` (**13 files, 70 tests passed**), `pnpm build`, Playwright E2E (**5 passed**, including the full `@journey` scenario), and dependency audits (`pip-audit`, `pnpm audit`) all passed. |

The latest PostgreSQL-backed run was executed against `ehospital_test` at head revision `0008`: **413 passed, 1 skipped, 37 warnings**. The single skip is the PostgreSQL-only BDD audit-mutation scenario; all four integration modules ran against the migrated database. Migration `0008` (role-code CHECK) was verified upgrade/downgrade/upgrade on the dedicated benchmark database `ehospital_perf`, which had first been freshly migrated `0001`→`0007` for the recorded benchmark.

## Sub-phase 1.7 — Gate hardening: DONE

| Deliverable | Evidence |
| --- | --- |
| AUD-002 | Migration `0006_audit_hardening.sql/.py`: `prev_hash`/`row_hash` columns, DB-side canonical payload + SHA-256 chain filled by a serialised `BEFORE INSERT` trigger, `verify_audit_chain()` function, `BEFORE TRUNCATE` guard on top of the 0002 UPDATE/DELETE trigger. Backfill lifts the update guard only inside the migration. |
| Chain helper | `shared/audit_chain.py` pure-Python primitive (`chain_hash`, `build_chain`, `verify_chain`) with unit tests for determinism, tamper detection and reorder detection. |
| RBAC matrix | `docs/security/phase-1-rbac-matrix.md` plus executable `tests/api/test_rbac_matrix.py`: **65** `/api/v1` routes mapped to required permission(s); asserts route coverage, 401 for every protected route, and 403 + `access:denied` audit entry on denial. |
| Segregation of duties | `POST /patients/merge` requires `patient:merge` **and** `organization:manage`; role assignment/removal requires `user:manage` **and** `role:manage`; assertions in API tests and matrix doc. This is dual-permission enforcement, not a two-distinct-human maker/checker workflow. |
| Isolation | Cross-hospital and cross-branch IDOR negative tests on read, write, deceased, consent, timeline and search; client-supplied branch forgery rejected. |
| Demo seed | `scripts/seed/phase1_demo_seed.py` — deterministic UUID5 synthetic fixture (1 hospital, 2 branches, 4 role-separated users, 3 patients, consents and care relationships); synthetic-only README. |
| Traceability | `docs/traceability/matrix.csv` REC-001..REC-008, AUD-002, ADM/AUTH rows, and RBAC-001..004 updated with concrete test references and local-PostgreSQL status; RBAC-003 is honestly **PARTIAL** because care-relationship gating is enforced only on the break-glass endpoint. |
| Search performance | Migration `0007_search_indexes.sql/.py` adds trigram GIN indexes on patient/alias name and MRN fields plus `(hospital_id, mobile_last4)` btree; `PgPatientRepository.search()` uses `UNION` so the alias branch can use bitmap index scans. Reproducible synthetic benchmark `scripts/performance/phase1_patient_search_benchmark.py` ran in dedicated database `ehospital_perf` at **1,825,000 patient rows** (+100 alias rows): **PASS**, worst-case p95 **327.09 ms** against the ≤ 2,000 ms threshold, with correctness checks. Evidence: `docs/qa/phase-1-patient-search-performance.md`. |
| Final gates | PostgreSQL-backed pytest **413 passed / 1 intentionally skipped / 37 warnings** at revision `0008`, ruff check + format (176 files), mypy strict (113 files), import-linter (3 kept), bandit (exit 0), OpenAPI consistency, frontend typecheck/lint/Vitest **13 files, 70 tests**/build/E2E **5 passed**, and dependency audits (`pip-audit`, `pnpm audit`) all green. |
| Review remediation | Advisory independent review pass (AI-assisted, not human sign-off) returned **APPROVE WITH CONDITIONS**; M1 E2E stub now emits the timeline entry on registration POST, M2 optimistic-lock rowcount conflict, M3 LIKE wildcard escaping, M4 break-glass/care-relationship limitation documented and RBAC-003 marked PARTIAL, M5 migration `0008` role-code CHECK; stale local logs deleted. Residual Low findings are recorded in `docs/qa/phase-1-test-report.md` §6. |

One in-memory BDD scenario remains intentionally skipped because PostgreSQL trigger behavior
is verified by the live integration suite; the skip is documented and not counted as a pass.
Git evidence lives in the real repository `https://github.com/Romankhanfx01/E-HOSPITALS-.git`:
baseline `c8c71c5` on `origin/main` plus the per-file Phase 1 closure commits pushed to `main`
with a clean working tree. Hosted CI/PR-isolation results are not claimed from this local
session. Documented Phase 1 scope limitations requiring explicit human acceptance: REC-007 is
a domain-level guard only, segregation of duties is dual-permission (not two-distinct-human),
RBAC-003 per-patient read gating is not enforced (PARTIAL), browser E2E runs against
Playwright-stubbed API routes while the real server chain is proven by API/PostgreSQL
integration tests, and residual Low findings are recorded in `docs/qa/phase-1-test-report.md`
§6.

## Phase 1 gate readiness

Exit gate (demo + security review): RBAC matrix **green** with RBAC-003 **PARTIAL**
(care-relationship read gating not enforced in Phase 1; documented scope limitation), branch
isolation **green**, no open Critical/High findings in the independent reviews, patient-search
performance **PASS** (1,825,000 synthetic rows, worst p95 327.09 ms), and the required browser
journey **PASS** against Playwright-stubbed API routes (5 browser scenarios including login →
role-filtered shell → registration → duplicate warning → populated timeline; real server
chain proven by API/PostgreSQL integration tests). See `docs/qa/phase-1-test-report.md`,
`docs/qa/phase-1-patient-search-performance.md`, and
`docs/security/phase-1-rbac-matrix.md`. **Named domain-owner approvals, explicit acceptance of
the documented scope limitations, and human sign-off are still required** — track them in
`docs/approvals/phase-1-approvals.md`; Phase 1 remains **PENDING / NOT CLOSED** and Phase 2
remains blocked.
