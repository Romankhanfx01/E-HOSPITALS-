# Phase 2 OPD Clinical UAT Checklist (Synthetic Data)

**Purpose:** Partial Clinical UAT for Phase 2 OPD only. Execute against a migrated PostgreSQL environment at Alembic `0016 (head)` using synthetic patients and identities. This checklist supplements automated evidence; it does not replace independent QA, physician review, or release approval.

**Current implementation evidence reviewed:** `docs/phases/phase-2-status.md`, `docs/qa/phase-2-test-report.md`, ADR-008/009/010, and the OPD API/UI modules. Automated evidence is green (backend 456 passed/1 skipped, frontend 72 tests, Playwright/axe 6 passed), but Clinical UAT and named sign-off remain outstanding. The appointment UI deliberately disables booking because its schedules/appointments API contract is not wired; do not record that as booking success.

## Synthetic test pack

Create and label all records `SYNTH-UAT-P2`:

- **Hospital/branches:** `HOSP-SYNTH-01`, `BRANCH-A`, `BRANCH-B`.
- **Doctors:** `DOC-A` (General Medicine, Branch A), `DOC-B` (Branch B), plus receptionist, nurse, pharmacist, and order-authorizer test users with only intended permissions.
- **Patients:**
  - `PAT-A`: living adult; allergy `penicillin`; active medication `amoxicillin` (or equivalent catalogue item) for safety checks.
  - `PAT-B`: living adult; no recorded allergy or medication; routine OPD visit.
  - `PAT-D`: synthetic deceased patient for downstream blocking checks.
  - `PAT-X`: patient in another branch/hospital for isolation negatives.
- **Catalogue/order data:** one active medicine, one inactive medicine, one duplicate-therapy pair, one orderable diagnostic item with price, one unavailable/unknown item, and one item with an interaction-provider response of `unknown/unavailable` if the test double supports it.
- Record IDs, seed/version, operator, environment, date/time zone, and screenshots/API payloads in the evidence column for every row.

## Execution and evidence convention

For each row record: **Result (PASS/FAIL/BLOCKED), tester, executed-at, test data IDs, expected result, observed result, evidence link (screenshot/request-response/audit ID), defect ID, and reviewer initials.** A PASS requires the expected safety behavior and an inspectable evidence artifact. BLOCKED is not PASS.

## UAT cases

| ID | Area / execution | Expected result and safety assertion | Result / evidence |
|---|---|---|---|
| S-01 | Create/view schedule for DOC-A in BRANCH-A; attempt overlap and outside-hours appointment; use two users on same appointment version. | Valid slot appears in the correct branch. Overlap/out-of-hours is rejected with an actionable message. Stale update returns conflict; no duplicate or silent overwrite. | Result: ___ Evidence: ___ Defect: ___ |
| S-02 | Open appointment calendar as receptionist; filter by date, doctor, branch, status. Attempt Confirm booking in the current UI. | Calendar context/filtering is correct. Current UI visibly keeps booking disabled and explains unavailable contract; tester must not treat this screen as server-backed booking evidence. If booking API is provided during UAT, verify create/reschedule/cancel/no-show, audit, and patient/doctor/branch association separately. | Result: ___ Evidence: ___ Defect: ___ |
| S-03 | Try appointment access/update with DOC-B, BRANCH-B, `PAT-X`, and unauthorized role. | Hospital/branch scoping and permissions prevent cross-branch/cross-hospital access; denial is visible and audited. | Result: ___ Evidence: ___ Defect: ___ |
| V-01 | Register `PAT-B` for a valid appointment/walk-in; generate token; view reception worklist and queue. | One visit and one token are created with correct patient, branch, doctor/service, status, and sequence. Duplicate submission is idempotent or rejected without a second token. | Result: ___ Evidence: ___ Defect: ___ |
| V-02 | Move token through each supported queue status (waiting/called/in-progress/completed/cancelled/no-show, as implemented); refresh with two users and submit stale version. | Only allowed transitions succeed; impossible/repeated transitions are rejected. Queue ordering and status survive refresh. Concurrent stale update returns conflict; audit trail identifies actor/time. | Result: ___ Evidence: ___ Defect: ___ |
| V-03 | Register `PAT-D`, and attempt visit/order/consultation actions for `PAT-D`; attempt cross-branch visit lookup. | Deceased-patient protection blocks unsafe downstream OPD actions with explicit reason. Cross-scope lookup fails. Verify no visit/token/order is persisted after rejection. | Result: ___ Evidence: ___ Defect: ___ |
| C-01 | Doctor opens assigned worklist for `PAT-B`, records vitals including valid and boundary values, enters ICD-10 diagnosis and clinical note. | Only authorized doctor can access/write the encounter. Required fields, units, ranges, and timestamp/author are clear. Invalid/implausible values are rejected or require an explicit documented override; no silent coercion. | Result: ___ Evidence: ___ Defect: ___ |
| C-02 | Finalize consultation; attempt edit/delete of finalized content; add an addendum; use a second user and stale version. | Finalization is explicit and auditable. Finalized content remains immutable; correction uses an attributed, timestamped addendum. Unauthorized edit/delete and stale update fail. Worklist status reflects finalization. | Result: ___ Evidence: ___ Defect: ___ |
| C-03 | Try to view/edit `PAT-X` consultation and use non-doctor roles. | Branch/hospital and permission boundaries hold for read and write paths. Denials create the required audit event without disclosing clinical content. | Result: ___ Evidence: ___ Defect: ___ |
| P-01 | Create prescription for `PAT-B` with active medicine, dose, route, frequency, duration, quantity, and instructions; save draft then finalize. | Medicine is resolved from the catalogue; required dosing fields and units are preserved; final prescription identifies patient, doctor, encounter, medicines, and timestamps. Draft/final lifecycle is clear. | Result: ___ Evidence: ___ Defect: ___ |
| P-02 | Prescribe penicillin-class medicine to `PAT-A` with recorded penicillin allergy. | Allergy warning/block behavior matches approved clinical policy, clearly names the source allergy, and requires documented doctor override if override is allowed. No silent finalization. Capture physician decision. | Result: ___ Evidence: ___ Defect: ___ |
| P-03 | Prescribe the duplicate-therapy pair to `PAT-A`; test inactive/unknown medicine and unavailable interaction-provider response. | Duplicate therapy and catalogue-state checks fire before finalization. Unknown interaction status is explicit and never presented as “safe.” System fails closed or routes to documented doctor review per approved policy. | Result: ___ Evidence: ___ Defect: ___ |
| P-04 | Finalize prescription; retry with stale version; attempt post-finalization edit/delete; inspect audit/history. | Optimistic locking prevents lost updates. Finalized prescription history is immutable and fully attributable. Correction uses the supported amendment/addendum path; audit records safety alerts, overrides, and finalization. | Result: ___ Evidence: ___ Defect: ___ |
| P-05 | Attempt prescription for deceased `PAT-D`, out-of-scope `PAT-X`, and unauthorized role. | Action is blocked before persistence; no medication order is created; denial and reason are auditable without leaking data. | Result: ___ Evidence: ___ Defect: ___ |
| O-01 | Compose an order for `PAT-B` with one valid diagnostic item; change quantity/service; submit twice with same idempotency key. | Item, price, currency, quantity, encounter, branch, and doctor are resolved authoritatively server-side. Total is correct; retry does not duplicate the order. Payment remains a no-side-effect boundary. | Result: ___ Evidence: ___ Defect: ___ |
| O-02 | Tamper client price/catalogue ID; submit unknown/inactive item; use an expired/stale catalogue price. | Server ignores/rejects client price and resolves current catalogue/pricing. Unknown/inactive/stale item cannot silently become billable/orderable; error is clear and order is not persisted. | Result: ___ Evidence: ___ Defect: ___ |
| O-03 | Submit order without credit override, then with the distinct authorized credit-override permission; try cross-branch/deceased patient. | Credit override (`order:credit_override`) is denied without the dedicated permission and audited with reason; authorized override records actor/reason. Cross-scope and deceased-patient orders are blocked before persistence. | Result: ___ Evidence: ___ Defect: ___ |
| O-04 | Refresh/reopen submitted order; attempt unauthorized modification; inspect audit and downstream boundary. | Order status and immutable pricing/item snapshots persist. No hidden payment, dispensing, stock, laboratory, radiology, or billing side effect occurs in this Phase 2 scope. | Result: ___ Evidence: ___ Defect: ___ |

## Required domain-owner review and sign-off

Each owner must review the executed evidence, failed/blocked cases, safety-alert behavior, and residual risks. A signature means **UAT evidence reviewed for this scope**, not authorization to diagnose, prescribe autonomously, or release beyond the stated Phase 2 boundary.

| Domain owner | Required review | Name / credential | Decision (PASS / PASS WITH CONDITIONS / FAIL) | Signature / date | Conditions or defect IDs |
|---|---|---|---|---|---|
| OPD medical lead / licensed doctor | Visits, queue, consultation, vitals, diagnosis entry, finalization/addenda | __________________ | __________________ | __________________ | __________________ |
| Prescribing-safety owner / licensed doctor or pharmacist | Catalogue, allergy, duplicate therapy, interaction unknowns, prescription immutability | __________________ | __________________ | __________________ | __________________ |
| Nursing/reception operations owner | Schedules, appointments, registration, token and queue workflow | __________________ | __________________ | __________________ | __________________ |
| Diagnostics/order owner | Order composition, catalogue/pricing resolution, credit override, boundaries | __________________ | __________________ | __________________ | __________________ |
| Privacy/RBAC owner | Branch isolation, least privilege, audit, deceased-patient and cross-scope negatives | __________________ | __________________ | __________________ | __________________ |
| Independent QA lead | Evidence completeness, exploratory execution, defects, release recommendation | __________________ | __________________ | __________________ | __________________ |
| Product/release owner | Scope acceptance and closure decision | __________________ | __________________ | __________________ | __________________ |

## Clinical safety gaps / release blockers identified before UAT

1. **No human Clinical UAT or named sign-off exists.** Automated tests and axe checks do not establish clinical acceptability.
2. **Booking is not server-backed in the current appointment UI.** The disabled Confirm booking control proves a known limitation, not an end-to-end appointment workflow. Execute S-01/S-02 only with this limitation explicit, or block the corresponding acceptance criterion.
3. **Interaction-provider behavior needs physician-approved policy.** The implementation exposes an interaction-provider boundary; UAT must verify what happens when the service is unavailable or returns unknown. Never infer safety from absence of a result.
4. **Safety-alert response policy is not evidenced in the reviewed status report.** Allergy and duplicate-therapy checks exist in scope, but a licensed doctor must approve whether each is hard-stop, override-with-reason, or warning-only, including audit requirements.
5. **Clinical input validation and override policy require explicit review.** Confirm vital ranges/units, diagnosis validity, dose/route/frequency/duration constraints, pediatric/weight-based handling if in scope, and whether invalid values fail closed. Do not assume unit tests establish safe clinical bounds.
6. **Phase 2 excludes pharmacy dispensing/stock, laboratory, radiology, billing, and payment.** UAT must verify no accidental side effects and must not claim those workflows are implemented.
7. **Independent QA verdict remains open.** Phase 2 cannot close on the current green automated evidence alone.

**Release gate:** Do not mark Phase 2 Clinical UAT PASS until every applicable row has executable evidence, every FAIL/BLOCKED row has an accepted disposition, the licensed doctor owners sign, and independent QA records a final verdict.