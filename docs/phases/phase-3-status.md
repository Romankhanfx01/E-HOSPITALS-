# Phase 3 — Laboratory Information System (LIS) Status and Gate Evidence

**Status:** **3.1–3.6 ENGINEERING COMPLETE (except LAB-009) — automated execution gates are green. Independent QA, Clinical UAT, and named human sign-off remain outstanding.**

## Scope implemented (LAB-001 through LAB-008, LAB-010)

| Slice | Requirement IDs | Migration | Tables / extension |
|---|---|---|---|
| 3.1 Catalogue | LAB-001 | `0019_lab_catalogue` | `lab_tests`, `lab_profiles`, `lab_parameters`, `lab_profile_items`, `reference_ranges`, `lab_catalogue_imports` |
| 3.2 Orders | LAB-002 | `0020_lab_orders` | `lab_orders`, `lab_order_items` (ALTER/backfill of starter schema) |
| 3.3 Samples | LAB-003 | `0021_lab_samples` | `lab_samples` (ALTER/backfill of starter schema) |
| 3.4 Results | LAB-004..006, LAB-008 (partial) | `0022_lab_results` | `lab_results`, `lab_result_items` (ALTER/backfill of starter schema) |
| 3.5 Critical values | LAB-007 (partial) | `0023_lab_critical_values` | `lab_critical_values` |
| 3.6 Quality control | LAB-010 | `0024_lab_qc_records` | `lab_qc_records` |

### 3.1 Catalogue (LAB-001)
- LOINC coding (`^[0-9]{5}-[0-9]$`); service-catalogue-linked authoritative pricing via `service_id`; age/sex effective-dated reference ranges.
- Staged catalogue import with department-head sign-off by a different user than the stager, non-blank `approval_note`, optimistic locking, transactional range closing.
- 15 routes under `/api/v1/lab`; permissions `lab:catalogue_read/manage/approve`.

### 3.2 Orders (LAB-002)
- Doctor order creation with indication/priority and authoritative catalogue `test_ids`; unique order ID; branch/hospital tenancy; cancel with optimistic locking.
- 4 routes; permission `lab:order_read/manage`. `_resolve_doctor_id` maps the acting `user_id` to the `lab_orders.ordered_by` doctor FK.

### 3.3 Samples (LAB-003)
- Sample collection with barcode, receipt, rejection and recollection lifecycle; branch/hospital tenancy.
- 5 routes; permission `lab:sample_read/manage`.

### 3.4 Results (LAB-004..006, LAB-008 partial)
- Result entry by item, submit/verify/amend/cancel with status guards and optimistic locking; verifier identity on `lab_results.verified_by`; version history preserved on amendment.
- 7 routes; permissions `lab:result_read/enter/verify/amend`.
- **Gaps vs SRS:** automatic H/L flagging, reference-range display, delta check, mandatory amendment reason, doctor re-notification, and external publish views are not yet implemented.

### 3.5 Critical values (LAB-007 partial)
- `lab_critical_values` with `UNACKNOWLEDGED` / `ACKNOWLEDGED` / `RESOLVED` lifecycle, `create` (`lab:critical_manage`), `acknowledge` and `resolve` (`lab:critical_acknowledge`), `read` (`lab:critical_read`).
- Status guards raise `ValueError` → 422 `VALIDATION_ERROR`; stale `version` raises `ConflictError` → 409 `CONFLICT`; cross-branch access returns 404.
- Mutating routes append hash-chained `AuditEvent` rows with `get_correlation_id()` using actions `lab:critical:create`, `lab:critical:acknowledge`, `lab:critical:resolve`.
- **Gaps vs SRS:** in-app/SMS/call-log alert delivery and the unacknowledged escalation dashboard are not yet implemented.

### 3.6 Quality control (LAB-010)
- Migration `0024` creates `lab_qc_records` with `IN_RANGE` / `OUT_OF_RANGE` / `RESOLVED` / `OVERRIDDEN` status checks, mandatory resolution actor/time/note and override actor/time/reason, optimistic-locking `version`, and a unique daily `(hospital_id, branch_id, lab_test_id, analyzer_code, control_lot, qc_date)` key.
- `QcVerificationGate` (`PgQcVerificationGate`) joins `lab_order_items` to tenant-scoped `lab_qc_records`: any `OUT_OF_RANGE` QC for the affected test blocks `LabResultService.verify` with `ConflictError` → 409 `CONFLICT` until resolved or manager-overridden with reason. Where no applicable QC exists, verification is not blocked.
- 5 routes (`POST /api/v1/lab/qc`, `GET /api/v1/lab/qc`, `GET /api/v1/lab/qc/{id}`, `POST /api/v1/lab/qc/{id}/resolve`, `POST /api/v1/lab/qc/{id}/override`); permissions `lab:qc_read/manage/resolve/override`.
- Mutating routes append hash-chained `AuditEvent` rows (`lab:qc:record`, `lab:qc:resolve`, `lab:qc:override`); `:override` requires a non-blank reason at the audit boundary.

## Cross-cutting
- `main.py` maps `ApplicationError` subclasses (`AuthorizationError`→403 `FORBIDDEN`, `NotFoundError`→404 `NOT_FOUND`, `ConflictError`→409 `CONFLICT`) to the single stable `{code, message, correlation_id}` error envelope for all LIS slices.
- Migrations `0020`–`0022` are idempotent extension migrations (`ADD COLUMN IF NOT EXISTS`, tenancy backfill, NOT NULL, indexes, permission inserts) because the starter `baseline.sql` already defines the underlying tables; all downgrades restored cleanly in the `downgrade 0019` → `upgrade head` verification.
- `0023` and `0024` applied cleanly to `ehospital`, `ehospital_test`, `ehospital_ci_sim` (all at head, empty of clinical data).
- OpenAPI contract regenerated (`packages/api-contract/openapi.json`) and `scripts/check_openapi.py` passes.
- Seed `scripts/seed/phase1_demo_seed.py` grants all 21 lab permissions to `ROLE_ADMIN` and the required subset to `ROLE_DOCTOR` (`lab:qc_read` only); re-run idempotently on `ehospital_test`.

## Automated evidence (PostgreSQL `ehospital_test`)

- Full pytest: **540 passed, 1 skipped, 38 warnings in 68.73s**.
- 3.6 integration tests (`test_phase3_6_qc_postgres.py`): **3 passed** — in-range allows verification, out-of-range blocks with 409 `CONFLICT`, resolve and manager override (mandatory reason) unblock verification, hash-chained audit (`lab:qc:record/resolve/override`), wrong status 422 `VALIDATION_ERROR`, stale version 409 `CONFLICT`, duplicate daily run 409, RBAC 403, cross-branch tenancy via annex user.
- 3.5 integration tests (`test_phase3_5_critical_values_postgres.py`): **3 passed** — create→acknowledge→resolve with hash-chained audit, wrong-status 422 `VALIDATION_ERROR`, stale version 409 `CONFLICT`, RBAC 403, cross-branch tenancy via annex user.
- RBAC matrix (`test_rbac_matrix.py`): **121 passed** (15 catalogue + 26 orders/samples/results/critical/QC routes mapped; OpenAPI sync enforced).
- `ruff check` and `ruff format --check` clean; `mypy --strict` clean (206 source files); `lint-imports` 3 contracts kept, 0 broken.

## Outstanding gates
- LAB-009 PDF report with hospital header, patient/MRN, order/sample IDs, collection/report times, ranges/flags, verifier, QR/barcode — not started.
- Listed SRS gaps in 3.4 and 3.5 above.
- Independent QA final verdict.
- Partial Clinical UAT and named human/domain-owner approval. AI does not sign human approval.
