# Phase 3 — Laboratory Information System (LIS) Status and Gate Evidence

**Status:** **3.1–3.5 ENGINEERING COMPLETE — automated execution gates are green. Independent QA, Clinical UAT, and named human sign-off remain outstanding. 3.6 QC is not started.**

## Scope implemented (LAB-001 through LAB-008, partial)

| Slice | Requirement IDs | Migration | Tables / extension |
|---|---|---|---|
| 3.1 Catalogue | LAB-001 | `0019_lab_catalogue` | `lab_tests`, `lab_profiles`, `lab_parameters`, `lab_profile_items`, `reference_ranges`, `lab_catalogue_imports` |
| 3.2 Orders | LAB-002 | `0020_lab_orders` | `lab_orders`, `lab_order_items` (ALTER/backfill of starter schema) |
| 3.3 Samples | LAB-003 | `0021_lab_samples` | `lab_samples` (ALTER/backfill of starter schema) |
| 3.4 Results | LAB-004..006, LAB-008 (partial) | `0022_lab_results` | `lab_results`, `lab_result_items` (ALTER/backfill of starter schema) |
| 3.5 Critical values | LAB-007 (partial) | `0023_lab_critical_values` | `lab_critical_values` |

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

## Cross-cutting
- `main.py` maps `ApplicationError` subclasses (`AuthorizationError`→403 `FORBIDDEN`, `NotFoundError`→404 `NOT_FOUND`, `ConflictError`→409 `CONFLICT`) to the single stable `{code, message, correlation_id}` error envelope for all LIS slices.
- Migrations `0020`–`0022` are idempotent extension migrations (`ADD COLUMN IF NOT EXISTS`, tenancy backfill, NOT NULL, indexes, permission inserts) because the starter `baseline.sql` already defines the underlying tables; all downgrades restored cleanly in the `downgrade 0019` → `upgrade head` verification.
- `0023` applied cleanly to `ehospital`, `ehospital_test`, `ehospital_ci_sim` (all at head, empty of clinical data).
- OpenAPI contract regenerated (`packages/api-contract/openapi.json`) and `scripts/check_openapi.py` passes.
- Seed `scripts/seed/phase1_demo_seed.py` grants all 17 lab permissions to `ROLE_ADMIN` and the required subset to `ROLE_DOCTOR`; re-run idempotently on `ehospital_test`.

## Automated evidence (PostgreSQL `ehospital_test`)

- Full pytest: **532 passed, 1 skipped, 38 warnings in 58.81s**.
- 3.5 integration tests (`test_phase3_5_critical_values_postgres.py`): **3 passed** — create→acknowledge→resolve with hash-chained audit, wrong-status 422 `VALIDATION_ERROR`, stale version 409 `CONFLICT`, RBAC 403, cross-branch tenancy via annex user.
- RBAC matrix (`test_rbac_matrix.py`): **116 passed** (15 catalogue + 21 orders/samples/results/critical routes mapped).
- `ruff check` and `ruff format --check` clean; `mypy` clean (28 source files); `lint-imports` 3 contracts kept, 0 broken.

## Outstanding gates
- Phase 3.6 QC (`lab_qc_records`, LAB-010) — not started; ERD schema to be designed before coding.
- LAB-009 PDF report with hospital header, patient/MRN, order/sample IDs, collection/report times, ranges/flags, verifier, QR/barcode — not started.
- Listed SRS gaps in 3.4 and 3.5 above.
- Independent QA final verdict.
- Partial Clinical UAT and named human/domain-owner approval. AI does not sign human approval.
