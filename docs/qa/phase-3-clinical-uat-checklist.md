# Phase 3 Clinical UAT Checklist — Laboratory Information System (Synthetic Data)

**Status:** CHECKLIST PREPARED — not yet executed by a named clinician/domain owner. Automated execution gates are green. This checklist supplements automated evidence; it does not replace independent QA, clinical review, or release approval. An AI agent may prepare the checklist and evidence links, but may not sign approval.

**Reviewed revision:** `d4e37bc` on `phase-3-completion/lab-gaps` (PR #7)
**Scope:** LAB-004–LAB-010 — result entry/verification/amendment, critical values and alerts, QC gate, reports/PDF, published views, RBAC/tenancy.
**Out of scope:** real patient data; proof of live SMS/email delivery; clinical decision-making validation; load/performance; browser UI automation (this build has no lab-specific screens).
**Environment:** Native PostgreSQL 15 at `C:/Users/ABD/.local/share/ehospital-pg`, `127.0.0.1:5432`, role `ehospital`/`ehospital`; `ehospital`/`ehospital_test` at Alembic `0025 (head)`; API on `127.0.0.1:8000`; frontend on `http://localhost:5173` if an existing screen is used; demo credentials `demo.admin` / `demo.doctor` / `demo.reception` / `demo.auditor` with `DemoPass123!`; all records labeled `SYNTH-UAT-P3`.

## Preconditions

- [x] Synthetic data only; every record is labeled `SYNTH-UAT-P3`.
- [x] PostgreSQL 15 healthy; `ehospital` and `ehospital_test` at `0025 (head)`.
- [x] Automated gates green: full backend 560 passed/1 skipped; targeted Phase 3.4/3.5/3.6 15 passed; RBAC matrix 132 passed; ruff/mypy/bandit clean; OpenAPI consistent; CI green.
- [ ] Reviewer name, role, organisation, and date recorded in the sign-off table.
- [ ] Test pack created and labeled; cleanup plan agreed.
- [ ] Catalogue provisioned: `SYN-E2E-CBC` (Complete Blood Count) / `WBC` 4.0–11.0 `10^9/L`, or an equivalent test with known ranges. The demo seed creates the laboratory department but not catalogue entries; use the test helper `ensure_lab_catalogue` or create via `POST /api/v1/lab/tests`, `/parameters`, and `/reference-ranges` with `lab:catalogue_manage`.
- [ ] Critical limits configured for the critical-value scenario (for example WBC critical low 2.0 / high 20.0, to be confirmed by the clinical owner), or use manual `POST /api/v1/lab/critical` and record which path was used.
- [ ] Entrant/verifier separation: provision separate synthetic users with `lab:result_enter` and `lab:result_verify` if the build supports it. Seeded `demo.admin` holds management/verify; `demo.doctor` is read-only for results. If separate accounts cannot be provisioned, record this as an environment limitation and have the clinical owner decide.
- [ ] API/PDF access confirmed; browser used only for existing screens.
- [ ] Cleanup agreed: delete `lab_notifications`, `lab_alert_deliveries`, `lab_reports`, `lab_critical_values`, and `lab_results` in that order (RESTRICT foreign keys), then orders/samples/patients as appropriate; or use a disposable database. The application has no hard deletes.
- [ ] Synthetic-data confirmation signed by the reviewer.

## Synthetic test pack

| Item | Value |
|------|-------|
| Hospital / branches | `HOSP-SYNTH-03` / `BRANCH-A`, `BRANCH-B` |
| Users | `demo.admin` (catalogue manage/approve, result enter/verify/amend), `demo.doctor` (result/publish/critical/notification read), `demo.reception` (visit/order context), `demo.auditor` (read-only). Add temporary entrant/verifier accounts if provisioned. |
| Patients | `SYNTH-UAT-P3-P1` (F), `P2` (M), `P3` (F); DOB `1990-01-01`; split across branches |
| Visits | OPD visits `V-P3-P1`…`V-P3-P3` |
| Orders | STAT and routine; one lab order item per result POST (a second POST on the same item returns 409) |
| Samples | Collect/receive; one rejection/recollection if testing LAB-003 |
| QC | Analyzer `SYN-ANALYZER-1`, lot `SYN-LOT-P3`; in-range control 7.0 (accepted 6.0–8.0), out-of-range 9.9 |
| WBC range | 4.0–11.0 `10^9/L`; example critical limits 2.0 / 20.0 (clinical owner to confirm) |
| Data prefix | All names/comments start with `SYNTH-UAT-P3` |

## Scenarios

| ID | Clinical workflow | Steps / expected result | Automated evidence | Pass / notes |
|----|-------------------|-------------------------|--------------------|-------------|
| UAT-01 | Catalogue and authorisation | Authorised manager creates/imports a test, parameter, effective-dated range, and critical limits; approval by a different user with a non-blank note; stale version returns 409; unauthorised user returns 403. | Catalogue tests and RBAC matrix; demo seed lacks catalogue entries | [ ] |
| UAT-02 | Order and sample | Doctor creates a STAT/routine order with a valid catalogue test; invalid test rejected; order is tenant-scoped; sample collected/received; reject/recollection lifecycle works; cross-branch access is denied. | LAB-001–003 integration/RBAC evidence | [ ] |
| UAT-03 | Result entry and automatic flags | Enter 7.0 → `NORMAL` with range 4.0–11.0; enter 1.2 → `LOW`; when `delta_check_pct` is configured, enter a previous result and a new value to confirm delta fields; when unset, delta fields are null; submit. | `test_result_entry_automatic_hl_flag_and_reference_range`, `test_result_delta_check_absent_when_no_delta_pct` | [ ] |
| UAT-04 | Draft/publish visibility | Entered and submitted results are absent from `/published/results`; after verification the result appears; a report exists only after verification; published report returns 404 before verification. | `test_draft_result_invisible_on_publish_view`, `test_published_report_view_requires_verified_or_amended` | [ ] |
| UAT-05 | Verification and verifier identity | Verify with a verifier; `verified_by` equals the JWT actor; `lab:result:verify` audit event exists; stale version returns 409; wrong status returns 422; doctor attempt to enter returns 403. | `test_verifier_identity_recorded_on_verify`; RBAC matrix | [ ] |
| UAT-06 | Amendment lineage | Amend with a mandatory reason; new `AMENDED` row has `version_no + 1`, `amended_from_result_id`, and the reason; original remains `VERIFIED`/immutable; audit `lab:result:amend`; `AMENDED_REPORT` notification exists; a new report is available; published view shows amended and original (confirm presentation). | `test_amendment_preserves_original_records_reason_marker_renotify` | [ ] |
| UAT-07 | Critical auto-alert and acknowledgement | Configure critical limits; enter/verify a breach such as 1.2; confirm automatic `lab_critical_value`, `lab:critical:create` audit, unacknowledged listing, acknowledgement, resolution, escalation dashboard, and delivery tracking. In-app delivery is `DELIVERED`; SMS/CALL_LOG is `PENDING` with the no-gateway message. If no critical limits are configured, create the critical record manually with `POST /api/v1/lab/critical` and record the path. | `test_critical_value_lifecycle_and_hash_chained_audit` and related 3.5 tests | [ ] |
| UAT-08 | Critical RBAC and tenancy | Cross-branch access returns 404; unauthorised role returns 403; stale version returns 409; wrong status returns 422; no data is leaked. | `test_critical_value_rbac_and_branch_isolation`, `test_critical_value_status_and_optimistic_locking` | [ ] |
| UAT-09 | QC in range | Record an in-range QC (7.0, accepted 6.0–8.0) for the test/analyzer/lot/date; verification succeeds; audit events exist. | `test_qc_gate_blocks_verification_until_resolved_or_overridden` (in-range path) | [ ] |
| UAT-10 | QC out-of-range gate | Record 9.9 → `OUT_OF_RANGE`; verification is blocked with 409 `CONFLICT`; resolve with a note unblocks; manager override with a mandatory reason unblocks; duplicate daily run returns 409; stale version 409; wrong status 422; RBAC/tenancy denied. | `test_qc_gate_blocks_verification_until_resolved_or_overridden`, `test_qc_status_optimistic_locking_and_validation`, `test_qc_rbac_and_branch_isolation` | [ ] |
| UAT-11 | Report and PDF | After verification, a report is auto-created; `GET /api/v1/lab/reports?lab_result_id=...` returns it; PDF returns 200 `application/pdf`; visually inspect or decode the QR and Code128; `GET /api/v1/lab/reports/verify?code=...` returns the report; published report view returns 200; an unknown/tampered code fails. | `test_pdf_report_includes_qr_and_barcode` (PDF + authenticity round-trip; symbology decode is manual) | [ ] |
| UAT-12 | Amendment re-notification | After amendment, a `LabNotification` of kind `AMENDED_REPORT` exists; in-app acknowledgement works; SMS/call status is `PENDING` without a gateway; no false SMS-delivery claim is made. | `test_amendment_preserves_original_records_reason_marker_renotify` | [ ] |
| UAT-13 | RBAC and tenancy | Unauthorised role returns 403; cross-branch returns 404; no cross-tenant data is returned; denied mutations are auditable where required. | RBAC matrix 132 passed; 3.4/3.5/3.6 tenancy tests | [ ] |
| UAT-14 | Optimistic locking and status guards | Stale `version` returns 409; invalid transitions return 422; cancel/amend guards hold; no hard delete is available; published history remains intact. | 3.4/3.5/3.6 status/locking tests | [ ] |
| UAT-15 | Published-view presentation (clinical review) | After amendment, confirm the list/report presents the amended row as current and the original as history; check for misleading duplicate values; clinician signs off the presentation. | Observation; published view includes `VERIFIED` and `AMENDED` by design | [ ] |

## Execution record

| Scenario | Executed by | Date | Result (PASS/FAIL/BLOCKED) | Evidence / notes |
|----------|-------------|------|---------------------------|------------------|
| UAT-01 |  |  |  |  |
| UAT-02 |  |  |  |  |
| UAT-03 |  |  |  |  |
| UAT-04 |  |  |  |  |
| UAT-05 |  |  |  |  |
| UAT-06 |  |  |  |  |
| UAT-07 |  |  |  |  |
| UAT-08 |  |  |  |  |
| UAT-09 |  |  |  |  |
| UAT-10 |  |  |  |  |
| UAT-11 |  |  |  |  |
| UAT-12 |  |  |  |  |
| UAT-13 |  |  |  |  |
| UAT-14 |  |  |  |  |
| UAT-15 |  |  |  |  |

## Human sign-off

| Field | Value |
|-------|-------|
| Reviewer name |  |
| Role / organisation |  |
| UAT date |  |
| Reviewed revision / commit | `d4e37bc` (PR #7) |
| Synthetic data confirmed |  |
| Clinical UAT result |  |
| Exceptions / safety concerns |  |
| Approval decision |  |
| Reviewer signature / written confirmation |  |

**Rule:** Do not change Phase 3 status to complete or clinically releasable until every required scenario is executed, all exceptions are resolved or explicitly approved, and the named human approval is recorded here. This checklist was prepared by an AI assistant and may not be signed by one.
