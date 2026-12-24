# Phase 10 (confirmed) — SRS-derived remaining scope

**Status:** HUMAN-CONFIRMED — 2026-12-25 (chat; PR #9 merged as commit `79f153e`). Muhammad confirmed the proposed Phase 10 document and the 10.1–10.6 order as a reference/phase plan only. This creates no phase and starts no work; it authorizes no implementation. SRS ID acceptance/priority, TBD-01–12 decisions, and named-role sign-off remain open. `EHP-PHASE-001` is unchanged, and phase numbers 0–9 are not renumbered. If the SRS is later rejected or reprioritized, this file must be updated or archived with a reason.

**Source:** `docs/source/ehospital-features-srs-requirement-list.md` — EHC-SRS-001 v0.1, dated 24 Dec 2026. It captures features of eHospital.com.pk, a separate product by Megasoft IT Solutions, Islamabad. It is not an approved SRS for this project and does not authorize implementation.

**Position in the phase sequence:** last. Confirmed as Phase 10 on 2026-12-25, after Phase 9 (Phase 2 scope, which needs separate approval). It remains a reference/phase plan; confirmation does not authorize implementation, and the SRS ID/TBD decisions below are still required before any slice.

## 1. Purpose and authority

- Give one place where the 76 SRS rows are mapped to the existing 0–9 phase sequence, with honest status and the gaps that have no plan phase.
- Keep the SRS catalog separate from approved scope. The SRS is a catalog/proposal; priorities are proposals for Muhammad's decision, not facts about the analysed product.
- Name the decisions needed before any SRS-derived work can become a baseline.
- State what is already implemented, what is only claimed, and what has no plan phase — without inflating coverage.

**Authority rules:**

1. The SRS is not approved. No requirement in it is verified by logging into the product; no account was created and no form was submitted.
2. `D` = demonstrated in a demo video. `C` = claimed in website marketing text only. `M` = menu item seen, workflow not demonstrated. `C` must be checked by a live demo or vendor document before it is treated as a real capability.
3. Priority `P1`/`P2`/`TBD` is a proposal. Only Muhammad can accept, reject or reprioritize an ID.
4. The SRS TBD log (`TBD-01`–`TBD-12`) is separate from the EHP plan's TBD list. Both use `TBD-01`–`TBD-12`, but the topics are different. Never cross-reference by number alone.
5. No implementation is authorized by this document or by the SRS.

## 2. Current position (ground truth)

| Item | Current position |
|---|---|
| Phase 0 | Gate decisions recorded 18 Dec 2026; sub-phase 1.1 authorized. Formal named-role signatures still to be collected. |
| Phase 1 | Formally closed: demo + security review, human sign-off, named domain-owner approvals and limitation acceptance recorded. |
| Phase 2 (OPD) | In progress. All automated execution gates are green; independent QA verdict, partial Clinical UAT and named human sign-off remain outstanding. |
| Phase 3 (Laboratory) | 3.1–3.7 engineering complete (LAB-001 through LAB-010); 3.7 merged. Automated gates are green. Independent QA, Clinical UAT and named sign-off remain outstanding. The `phase-3-status.md` header was updated to 3.1–3.7. |
| Phases 4–8 | No Phase 4–8 work is recorded in the repository. |
| Phase 9 | Phase 2 scope (portal, mobile, interfaces, multi-branch): separate approval, not started in Release 1. |
| Phase 10 | Confirmed 2026-12-25 as a reference/phase plan only (PR #9, commit `79f153e`). No implementation started; 76 SRS IDs, TBD-01–12, and named sign-off remain open. |
| `docs/phases/current.md` | Updated 2026-12-25: Phase 3.1–3.7 engineering complete, Phase 2 in progress, Phase 10 confirmed as a reference plan only. |

**Code reality (this project):**

- Dedicated backend modules exist for `identity`, `organization`, `patient`, `reception`, `clinical`, `medicine`, `order_composer` and `lis`.
- There is no dedicated module for `radiology`, `pharmacy`, `aesthetic`, `accounts` or `reporting`.
- The traceability matrix contains `billing`, `inventory` and `reporting` rows under project requirement IDs, but those rows are not SRS `FR-` coverage. Do not treat them as proof that an SRS item is implemented.

**Traceability caveats:**

- `docs/traceability/matrix.csv` has 247 data rows: 140 `OUT OF SCOPE`, 69 `NOT STARTED`, 38 other.
- It contains no `FR-` requirement IDs. `LAB-011` is provisional and `NOT STARTED`; it is not `FR-LAB-011`.
- It has duplicate IDs: `REC-005`/`REC-007` and `OPD-001`/`OPD-008`. `CLIN-001` has an empty result.
- Therefore the matrix is a project traceability tool, not an SRS coverage report. An `FR-` mapping must be added only after Muhammad accepts the SRS IDs.

**Product limits (honest, not hidden):**

- No live SMS, email or WhatsApp gateway is assumed. Critical SMS/`CALL_LOG` deliveries are `PENDING` with logged no-gateway messages; synthetic data only.
- `FR-LAB-011` is not implemented as a WhatsApp report link/QR flow. The existing work is PDF QR/barcode plus a verification URL only.
- No SRS requirement has been verified by login. `C` rows remain website claims; `M` rows remain menu-only observations.

## 3. The SRS catalog in one table

76 rows: 38 `P1`, 31 `P2`, 7 `TBD`. Evidence tokens total 48 `D`, 20 `C`, 16 `M`; combined cells such as `C/D` count each letter once. `FR-PHA-012` has `—` evidence and no token.

| Module | SRS IDs | n (P1/P2/TBD) | Evidence tokens | Plan phase(s) in EHP-PHASE-001 | Status / gap |
|---|---|---|---|---|---|
| SYS — System-wide | FR-SYS-001–015 | 15 (8/3/4) | D12, C3 | Phase 1 (login, roles, dashboards, lists, billing pattern, print), Phase 7 (notifications, audit, performance), Phase 9 (multi-branch, mobile/offline TBD) | Identity/permissions exist. Impersonation, offline, mobile and performance targets are TBD-gated. `SYS-011`/`SYS-012` need a confirmed notification/report path. |
| REC — Reception & Token | FR-REC-001–012 | 12 (7/5/0) | D8, M3, C1 | Phase 1 (patient/reception), Phase 2 (visits, tokens, appointments), Phase 9 (multi-branch/appointments) | Reception module exists. Services/bundles, emergency, certificates and appointment booking are menu-only or claimed; not demonstrated. Phase 2 is in progress. |
| OPD — OPD & Doctor | FR-OPD-001–004 | 4 (4/0/0) | D2, C2, M1 | Phase 2 (consultation, e-prescription, order composer) | Phase 2 is in progress. Doctor checkup/history and doctor records are not claimed as complete. |
| IPD — IPD & Wards | FR-IPD-001–003 | 3 (0/3/0) | M2, C3 | No plan phase in EHP-PHASE-001 | Gap. No dedicated IPD module. Admission, rooms/beds and discharge bill are menu/claim only. Proposed 10.1. |
| LAB — Laboratory | FR-LAB-001–011 | 11 (7/4/0) | D10, M1, C1 | Phase 3 (3.1–3.5), Phase 7 (notifications/audit/performance) | Engineering complete for LAB-001–010. `LAB-011` is not implemented as a WhatsApp report link/QR flow; PDF QR/barcode + verification URL only. QA/UAT/sign-off outstanding. |
| RAD — Radiology | FR-RAD-001–005 | 5 (3/2/0) | D4, C1 | Phase 5 (5.1–5.5), Phase 7 (audit/notifications) | No dedicated module; not started. `RAD-005` (X-ray/ultrasound report entry) is claimed; PACS/DICOM is not in Release 1. Proposed 10.5. |
| PHA — Pharmacy | FR-PHA-001–012 | 12 (6/5/1) | D8, M2, C1 | Phase 4 (4.1–4.6), Phase 6 (billing/inventory/procurement) | No dedicated module; not started. `PHA-012` is TBD (prescription-to-sale flow). Proposed 10.5. |
| AES — Aesthetic | FR-AES-001–005 | 5 (0/5/0) | M3, D2, C2 | No plan phase in EHP-PHASE-001 | Gap. No dedicated AES module. Packages, appointments and own inventory are claimed/menu only. Proposed 10.2. |
| ACC — Accounts | FR-ACC-001–005 | 5 (2/1/2) | M3, C3, D1 | Phase 6 (billing, payments, approvals, cashier shifts), Phase 7 (reports/audit), Phase 8 (migration/acceptance) | No dedicated ACC module. Doctor shares, Partners and accurate reports are claimed/TBD-gated. Proposed 10.3. |
| RPT — Reports & HR | FR-RPT-001–004 | 4 (1/3/0) | C3, M1, D1 | Phase 7 (reports), Phase 8 (acceptance), Phase 9 (analytics) | No dedicated RPT module. HR records and salaries are not in the plan's report scope; report catalogue is TBD-10. Proposed 10.4. |

## 4. Confirmed Phase 10 sub-phases (implementation not authorized)

Each sub-phase follows the EHP-PHASE-001 universal Definition of Done and its own exit gate. No slice starts until the remaining TBD decisions and SRS ID acceptance are recorded; this confirmation does not itself authorize implementation.

| Proposed sub-phase | SRS IDs | Why it is in Phase 10 | Entry decisions | Exit evidence |
|---|---|---|---|---|
| 10.1 IPD & wards | FR-IPD-001, 002, 003 | No plan phase; admission, rooms/beds and discharge bill are gaps. | Admission/bed/discharge rules; consent and deceased-patient handling; billing hand-off. | UAT, RBAC/branch/audit tests, migration and rollback evidence. |
| 10.2 Aesthetic | FR-AES-001–005 | No plan phase; procedures, packages, appointments and own inventory are gaps/claims. | Service/procedure catalogue; package rules; inventory ownership; appointment rules. | UAT, stock/reconciliation check if inventory is in scope, audit tests. |
| 10.3 Accounts gaps | FR-ACC-003, 004, 005 | Plan has billing/payments/approvals, but doctor shares, Partners and accurate reports are not defined. | Doctor-share rules (TBD-08); meaning of Partners (TBD-09); report catalogue (TBD-10). | Finance/reconciliation UAT, approval/audit tests, signed reconciliation. |
| 10.4 Reports & HR gaps | FR-RPT-001, 002, 003 (FR-RPT-004 as support) | Plan has reports, but HR records and salaries are not in the plan's report scope; daily report catalogue is TBD-10. | HR/payroll rules; report catalogue; data retention. | Management UAT, report reconciliation to source, audit tests. |
| 10.5 SRS leftovers and integrations | FR-LAB-011, FR-RAD-005, FR-PHA-012, FR-SYS-006, FR-SYS-013/014/015; NFR-001/002/005 | These are SRS leftovers or TBD-gated items not fully covered by phases 3–9. | TBD-01/02/03/04/07/11 decisions; WhatsApp/API/integration approvals; no-gateway limitation acceptance. | Per-item acceptance criteria, integration test or explicit no-gateway record, UAT, audit. |
| 10.6 TBD-gated remainder | Any SRS FR still `TBD` after decisions | Nothing can be sliced while a blocking TBD is open. | Muhammad's decision per ID; explicit defer if refused. | Decision record; no implementation until approved. |

**Explicitly not in Phase 10:** pricing/licensing, internal architecture, UI design, blog articles, and any feature not shown or claimed in the SRS. PACS/DICOM, HL7/ASTM interfaces, a mobile app and a patient portal are integration/scope decisions; they belong to Phase 9 (separate approval) or a new approval, not to an automatic slice.

## 5. SRS TBD log — decisions needed before baseline

| ID | Question | Why it matters | SRS items affected | Decision owner |
|---|---|---|---|---|
| TBD-01 | Offline mode: which modules work offline, conflict resolution, sync limit? | Claimed but not demonstrated; high design impact; data-loss risk. | FR-SYS-013 (primary); FR-SYS-003/005 related; NFR-002. | Hospital Admin + IT, with Solution Architect. |
| TBD-02 | Mobile app: Android/iOS, roles, features? | Claimed only; platform, store and scope affect cost and security. | FR-SYS-014 (primary). | Hospital Admin + IT. |
| TBD-03 | Performance targets in numbers (users, records, response time)? | "Fast" is not testable; blocks NFR acceptance. | FR-SYS-015 (primary); NFR-001; FR-RPT-004/FR-REC-008/FR-LAB-007 analytics related. | Hospital Manager + IT/Performance owner. |
| TBD-04 | Admin login-as: who may use it, is it audited, can it be disabled? | Security risk if uncontrolled. | FR-SYS-006 (primary). | Hospital Administrator + IT/Security owner. |
| TBD-05 | Critical lab values: who is notified, how, and is acknowledgement recorded? | Patient safety. | FR-LAB-005 (primary); FR-LAB-004/007/010 related. | Lab Manager + Medical Director. |
| TBD-06 | Refund/audit: who approves refunds, what does "audited" record, is the trail tamper-evident? | Finance control. | FR-RAD-004 (primary); FR-SYS-008, FR-ACC-002/005 related. | Finance Head + Hospital Administrator. |
| TBD-07 | Does doctor prescription flow into pharmacy sale and lab/radiology orders automatically? | Core clinical workflow not demonstrated. | FR-PHA-012 (primary); FR-OPD-002/003, FR-LAB-001/002, FR-RAD-001/002 related. | Medical Director + Pharmacy Manager + Lab/Radiology leads. |
| TBD-08 | Doctor share rules: percentage/fixed, per service, settlement cycle? | Accounts correctness. | FR-ACC-003 (primary); FR-REC-007/008, FR-LAB-007 related. | Finance Head + Hospital Administrator. |
| TBD-09 | What is "Partners" in this system? | Unexplained menu; commercial/legal meaning unclear. | FR-ACC-004 (primary). | Hospital Administrator + Finance Head. |
| TBD-10 | Exact report catalogue for daily/accounts/HR reports? | "Accurate reports" is not a specification. | FR-RPT-001 (primary); FR-ACC-005, FR-RPT-004 related. | Hospital Administrator + Finance/HR owners. |
| TBD-11 | Required integrations: WhatsApp API type, SMS, payment gateway, analyser, PACS/DICOM, HL7/FHIR? | Scope and cost; no-gateway limits. | NFR-005; FR-SYS-011/012, FR-LAB-011, FR-RAD-005 related. | Hospital Administrator + IT/Integration owner. |
| TBD-12 | Pricing/licensing model to benchmark against? | Commercial comparison only; no public price. Old PKR snippets are unverified and must not be used as fact. | No FR row; commercial note only. | Hospital Administrator + Procurement. |

**Numbering warning:** the EHP plan uses its own TBD numbers for different topics (for example plan TBD-04 lab two-person verification, TBD-05 doctor registration-expiry, TBD-06 MRN format). Do not treat SRS TBD-04/05/06 as the same items. Use the topic, not the number.

## 6. What happens after confirmation

1. Phase 10 and the 10.1–10.6 order were confirmed on 2026-12-25. Remaining: accept, reject or reprioritize the 76 SRS IDs; resolve or explicitly defer TBD-01–12; clarify the numbering collision with the EHP plan; record named-role sign-off with dates.
2. After those decisions, expand accepted IDs into a full SRS section with acceptance criteria, then slice them into sub-phases using the universal DoD.
3. Add an `FR-` mapping to the traceability matrix only after acceptance; keep the existing project-ID rows and their caveats.
4. Implement nothing until those decisions and named sign-off are recorded. No AI signature, no fabricated UAT results, no fabricated approvals.

**Definition of Done for any 10.x slice:** migration applied and reversible/forward-fixable; domain and application tests; RBAC, hospital/branch scope and audit negative tests; OpenAPI and frontend client regenerated and compiling; UI loading/empty/error/permission states and keyboard/accessibility checks; lint, types, architecture rules and security scans clean; module README updated; phase status updated with evidence; traceability row added. No TODO without an ADR or open-question entry.

## 7. Decisions required from Muhammad

1. Accept, reject or reprioritize the 76 SRS IDs — or confirm the SRS is reference-only for this project.
2. Phase 10 and its 10.1–10.6 order were confirmed on 2026-12-25; confirm the accepted SRS ID list and the TBD-01–12 decisions or explicit deferrals.
3. Resolve or explicitly defer SRS TBD-01–12; clarify the numbering collision with the EHP plan.
4. Confirm how IPD, AES, ACC and RPT gaps map to this project's own SRS/EHP plan, especially where the plan has no phase.
5. Decide integrations and the no-gateway position: WhatsApp API type, SMS, payment, analyser, PACS/DICOM, HL7/FHIR.
6. Confirm that no pricing/licensing fact is inferred from the website or old search snippets.
7. Record named-role sign-off with dates. AI cannot sign human approval.

## 8. Evidence and limitations of this document

- This document is derived from a draft catalog (EHC-SRS-001 v0.1) of a separate product. It is now a confirmed reference/phase plan on `main` (commit `79f153e`, PR #9), not a new SRS baseline and not an approved implementation scope. Confirmation covers the phase plan and sub-phase order only; it does not approve the SRS, authorize code, or replace human sign-off.
- It does not claim that any SRS requirement is implemented in this project. It records current project reality and gaps only.
- It does not invent UAT results, signatures, dates or decisions. The Phase 3 approvals file remains an unsigned template.
- It does not modify `EHP-PHASE-001`, the traceability matrix, or any implementation.
- If the SRS is rejected or reprioritized, this file becomes stale and should be updated or archived with a reason.

## 9. Next actions

- **Human (2026-12-25):** approved the proposed Phase 10 document and 10.1–10.6 order as a reference map. Still required: accept/reprioritize the 76 SRS IDs; resolve or explicitly defer TBD-01–12; clarify the numbering collision with the EHP plan; record named-role sign-off with dates. No implementation follows until those are recorded.
- **AI (only after explicit approval):** expand accepted IDs into a full SRS section with acceptance criteria; slice into sub-phases; add the `FR-` mapping; update status and traceability. No merge or implementation without the stated approval.
- **Separate, not part of this document:** PR #8 (Phase 3 closure docs) is awaiting the human merge; Phase 2/3 independent QA, Clinical UAT and named sign-off remain outstanding.
