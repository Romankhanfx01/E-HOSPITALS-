# eHospital.com.pk Features — SRS-Format Requirement List

## Document control

| Field | Detail |
|---|---|
| Document ID | EHC-SRS-001 |
| Version | 0.1 (Draft for Muhammad's approval) |
| Date | 24 Dec 2026 |
| Source | Public analysis of https://ehospital.com.pk/ — all public pages and all 4 demo videos watched completely (Hospital 5:00, Pharmacy 3:00, Aesthetic 2:56, Laboratory 3:27) |
| Source report | `ehospital-software-features-capture.md` (same folder) |
| Status | Requirement capture only. This is NOT an approved SRS baseline and does not authorise implementation. |
| Product analysed | eHospital by Megasoft IT Solutions, Islamabad (a separate product from Muhammad's own E-Hospital HMIS documents) |

## 1. Purpose

To convert the captured features of ehospital.com.pk into an SRS-format requirement list with stable IDs, so each feature can be traced, prioritised, compared against Muhammad's own E-Hospital SRS, and later accepted or rejected one by one.

## 2. Scope

**In scope:** the 9 modules shown on the site — Reception & Token, OPD & Doctor, IPD & Wards, Laboratory, Pharmacy, Radiology, Aesthetic, Accounts, Reports & HR — plus system-wide functions demonstrated in the videos (login, roles, branches, billing pattern, print/WhatsApp/QR outputs).

**Out of scope:** pricing and licensing (none public), internal architecture, database design, UI design, and any feature not shown or claimed on the public site/videos. Blog articles (187 templated SEO posts) are excluded as evidence.

## 3. Evidence and priority legend

| Code | Meaning |
|---|---|
| D | Demonstrated in actual software screens in a demo video |
| C | Claimed in website marketing text only, not demonstrated |
| M | Menu item seen in software, workflow not demonstrated |

Priority is a **proposal for Muhammad's decision**, not a fact about the analysed product: **P1** = MVP candidate, **P2** = later phase, **TBD** = needs his decision before it can be prioritised.

## 4. Actors

Admin, Receptionist, Doctor, Laboratory Staff, Radiology Staff, Pharmacist, Aesthetic Clinic Staff, Accountant, HR/Staff Manager, Patient (report receiver via WhatsApp/QR only; no patient portal was shown).

## 5. Functional requirements

### 5.1 System-wide (SYS)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-SYS-001 | The system shall provide login with email and password, with a Remember Me option. | D | P1 |
| FR-SYS-002 | The system shall provide role-based dashboards for at least Admin, Reception, Laboratory, Pharmacy, and Aesthetic roles, showing the logged-in role. | D | P1 |
| FR-SYS-003 | The system shall show an online/offline status indicator to the logged-in user. | D | P1 |
| FR-SYS-004 | The system shall support multiple branches, with a branch selector (including "All Branches") on dashboards and list filters. | D | P2 |
| FR-SYS-005 | The system shall provide a manual Sync Now action for data synchronisation. | D | P2 |
| FR-SYS-006 | The system shall allow an Admin to log in as another user (impersonation) and return to the Admin session ("Back to Admin"). Security rules for this are TBD-04. | D | TBD |
| FR-SYS-007 | List screens shall support search, date-range, status, branch, and doctor filters with Apply/Clear, plus pagination. | D | P1 |
| FR-SYS-008 | Billing screens shall follow one pattern: total, discount, amount paid, remaining balance, and refund action. | D | P1 |
| FR-SYS-009 | The system shall support payment accounts including Cash, Bank, Panel, and Insurance. | D | P1 |
| FR-SYS-010 | The system shall produce A4 print and thermal print outputs for receipts/reports. | D | P1 |
| FR-SYS-011 | The system shall share receipts/reports to the patient via WhatsApp. | D | P1 |
| FR-SYS-012 | The system shall support QR-code based report tracking (scan or paste report code). | D | P2 |
| FR-SYS-013 | The system shall work online and offline, syncing data later. (Claimed; offline behaviour, conflict rules, and limits not demonstrated — TBD-01.) | C | TBD |
| FR-SYS-014 | The system shall provide mobile application access. (Claimed; platform, store links, and feature scope not shown — TBD-02.) | C | TBD |
| FR-SYS-015 | The system shall load fast with no page loads. (Claimed; no measurable target given — must be quantified before use as an NFR, see NFR-001.) | C | TBD |

### 5.2 Reception & Token (REC)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-REC-001 | Reception shall search an existing patient by name, contact number, CNIC, or MR number. | D | P1 |
| FR-REC-002 | Reception shall add a new patient and generate an MR number. | D | P1 |
| FR-REC-003 | Reception shall create an OPD visit with OPD number, BP field, selected doctor, and doctor-fee include Yes/No option. | D | P1 |
| FR-REC-004 | Reception shall add services to a visit using a quantity/rate/subtotal table, with discount, nursing charges, amount paid, and payment account selection. | D | P1 |
| FR-REC-005 | Reception shall generate and print a patient token. | D | P1 |
| FR-REC-006 | Reception shall generate token and prescription together, or doctor prescription alone, from the OPD creation screen. | D | P1 |
| FR-REC-007 | The Reception dashboard shall show Expenses, Radiology Sale, Treatment Sale, Emergency Sale, and Total Collection cards. | D | P1 |
| FR-REC-008 | The Reception dashboard shall show analytics: collection of last 7 days, collection of last 12 months, payment split (Cash/Bank/Panel/Insurance), and Top 5 Doctors. | D | P2 |
| FR-REC-009 | Reception shall manage Services and Service Bundles. (Menu seen; bundle rules not demonstrated.) | M | P2 |
| FR-REC-010 | Reception shall record Emergency patients. (Menu seen; workflow not demonstrated.) | M | P2 |
| FR-REC-011 | Reception shall issue Certificates. (Menu seen; certificate types not demonstrated.) | M | P2 |
| FR-REC-012 | Reception shall book OPD appointments. (Claimed in module text; booking workflow not demonstrated.) | C | P2 |

### 5.3 OPD & Doctor (OPD)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-OPD-001 | The system shall maintain an OPD list with token number, doctor and date search, totals, and row actions View, Token, Receipt, Edit, Refund, WhatsApp, Delete. | D | P1 |
| FR-OPD-002 | The system shall support checkup recording and prescription printing for OPD patients. | C/D (prescription print shown from Reception; doctor checkup screen not shown) | P1 |
| FR-OPD-003 | The system shall show patient history to the doctor. (Claimed; history screen not demonstrated.) | C | P1 |
| FR-OPD-004 | The system shall manage doctor records (Doctors menu in Admin). | M | P1 |

### 5.4 IPD & Wards (IPD)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-IPD-001 | The system shall support patient admission to IPD. | C/M (menu + module text; no demo video) | P2 |
| FR-IPD-002 | The system shall manage rooms and beds (Room & Ward menu). | C/M | P2 |
| FR-IPD-003 | The system shall generate a discharge bill. | C | P2 |

### 5.5 Laboratory (LAB)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-LAB-001 | Lab staff shall create a sample for a patient with selected tests and referring doctor. | D | P1 |
| FR-LAB-002 | The system shall list samples/results with search by name/contact/CNIC/MR/lab number/doctor, date range, status, and branch filters, showing Lab No, Patient, Tests, Doctor, Date, Status, Total, Discount, Paid, Remaining. | D | P1 |
| FR-LAB-003 | Lab staff shall enter results with parameters, units, and reference ranges. | D | P1 |
| FR-LAB-004 | The system shall provide an Approval Queue for result approval. | D | P1 |
| FR-LAB-005 | Lab staff shall mark a result as Critical. (Critical-value notification rules not demonstrated — TBD-05.) | D | P1 |
| FR-LAB-006 | The Lab dashboard shall show an overdue tests alert. | D | P2 |
| FR-LAB-007 | The Lab dashboard shall show Today/Yesterday/Week/Month and date filters with Total Sale, Refund, Discount, Paid, Test, and Sample cards, collection analytics (last 7 days), and Top 5 Tests. | D | P2 |
| FR-LAB-008 | The system shall maintain a Lab Tests catalogue with Import and Export. | D | P2 |
| FR-LAB-009 | The system shall manage lab Departments. | M | P2 |
| FR-LAB-010 | The lab receipt shall show Lab No, Patient, MR, Doctor, tests, total/discount/paid/remaining, with A4 Print, Thermal Print, and WhatsApp actions. | D | P1 |
| FR-LAB-011 | Patients shall receive the lab report through a WhatsApp report link / QR tracking. | D/C | P1 |

### 5.6 Radiology (RAD)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-RAD-001 | Radiology staff shall create a test patient / radiology test entry. | D | P1 |
| FR-RAD-002 | The system shall list radiology records with search by report/patient/doctor/MR and date filters, with pagination. | D | P1 |
| FR-RAD-003 | Each radiology record shall support invoice, print, report, add-view, refund, WhatsApp, and delete actions. | D | P1 |
| FR-RAD-004 | The system shall support partial refunds, marked as audited. (Audit-trail depth not demonstrated — TBD-06.) | D | P2 |
| FR-RAD-005 | The system shall support X-Ray and ultrasound reports. (Claimed; report-entry screen not demonstrated. No PACS/DICOM shown.) | C | P2 |

### 5.7 Pharmacy (PHA)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-PHA-001 | The pharmacist shall make a POS sale (New Sale). | D (animated demo) | P1 |
| FR-PHA-002 | The system shall maintain a products catalogue searchable by name, code, or barcode. | D (animated demo) | P1 |
| FR-PHA-003 | The system shall alert on low stock and near-expiry medicines. | D (caption) | P1 |
| FR-PHA-004 | The pharmacist shall record purchases with supplier, date, invoice, product/barcode, pack quantity, unit quantity, rates, discount, bonus quantity, batch, and expiry. | D | P1 |
| FR-PHA-005 | Pharmacy purchase shall support keyboard shortcuts (F1 search, F2 supplier, F3 complete, F4 select supplier). | D | P2 |
| FR-PHA-006 | Stock deduction shall follow FIFO. (FIFO note shown on purchase screen; sale-side behaviour not demonstrated.) | D | P1 |
| FR-PHA-007 | The pharmacist shall process sale returns. | D (animated demo) | P1 |
| FR-PHA-008 | The system shall support stock adjustment. | M | P2 |
| FR-PHA-009 | The Pharmacy dashboard shall show today's sale, stock, expiry, and total purchase. | D (animated demo) | P2 |
| FR-PHA-010 | Pharmacy shall support Import & Export, Areas, and Contacts (suppliers/customers). | M | P2 |
| FR-PHA-011 | Pharmacy shall maintain a daily cash book. (Claimed in module text.) | C | P2 |
| FR-PHA-012 | Prescriptions shall link to pharmacy sale. (Not demonstrated; no e-prescription flow shown — TBD-07.) | — | TBD |

### 5.8 Aesthetic (AES)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-AES-001 | Aesthetic staff shall manage patients, procedures, treatments, services, diagnoses, and tests. | D/M | P2 |
| FR-AES-002 | Aesthetic staff shall create and list OPD visits with tokens, receipts, refunds, and WhatsApp sharing. | D | P2 |
| FR-AES-003 | The system shall support aesthetic appointments. | M/C | P2 |
| FR-AES-004 | The system shall support aesthetic treatment packages. (Claimed; package rules not demonstrated.) | C | P2 |
| FR-AES-005 | Aesthetic module shall include its own Inventory. | M | P2 |

### 5.9 Accounts (ACC)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-ACC-001 | The system shall maintain a daily Cash Book. | M/C | P1 |
| FR-ACC-002 | The system shall record Expenses. | D/M (dashboard card + menus) | P1 |
| FR-ACC-003 | The system shall calculate doctor shares. (Claimed; share rules not demonstrated — TBD-08.) | C | P2 |
| FR-ACC-004 | The system shall manage Partners. (Menu seen; meaning of Partners not explained — TBD-09.) | M | TBD |
| FR-ACC-005 | The system shall provide accurate accounts and reports. (Claimed; report list not shown — see FR-RPT-001.) | C | TBD |

### 5.10 Reports & HR (RPT)

| ID | Requirement | Evidence | Priority |
|---|---|---|---|
| FR-RPT-001 | The system shall provide daily reports. (Claimed; exact report catalogue not shown — TBD-10.) | C | P1 |
| FR-RPT-002 | The system shall manage staff records (HR menu). | M/C | P2 |
| FR-RPT-003 | The system shall process staff salaries. (Claimed; payroll rules not demonstrated.) | C | P2 |
| FR-RPT-004 | Dashboards shall provide collection/sales analytics and top-doctor/top-test rankings as specified in FR-REC-008 and FR-LAB-007. | D | P2 |

## 6. Non-functional requirements (only where evidence exists)

| ID | Requirement | Evidence | Note |
|---|---|---|---|
| NFR-001 | Performance: "fast, no page loads" is claimed without numbers. Before adoption, quantify (e.g. screen response time at a stated user/record load). | C | TBD-03 |
| NFR-002 | Availability/offline: online + offline with later sync is claimed; data-loss, conflict, and sync-time limits are unknown. | C | TBD-01 |
| NFR-003 | Security/compliance: no encryption, backup, access-control, audit, or regulatory information is published. Nothing can be captured; Muhammad's own SRS security baseline must decide this. | Not shown | TBD-04, TBD-06 |
| NFR-004 | Usability/language: software UI shown in English; Roman-Urdu captions in two videos; Urdu UI not shown. | D | — |
| NFR-005 | Integrations: only WhatsApp, A4/thermal print, and QR are shown. HL7/FHIR, lab analyser, PACS/DICOM, payment gateway, and accounting integrations are not shown. | D / Not shown | TBD-11 |

## 7. TBD log (decisions needed before this can become a baseline)

| ID | Question | Why it matters |
|---|---|---|
| TBD-01 | Offline mode: which modules work offline, how are conflicts resolved, what is the sync limit? | Claimed but not demonstrated; high design impact |
| TBD-02 | Mobile app: Android/iOS, which roles, which features? | Claimed only |
| TBD-03 | Performance targets in numbers (users, records, response time)? | "Fast" is not testable |
| TBD-04 | Admin login-as: who may use it, is it audited, can it be disabled? | Security risk if uncontrolled |
| TBD-05 | Critical lab values: who is notified, how, and is acknowledgement recorded? | Patient safety |
| TBD-06 | Refund/audit: who approves refunds, what does "audited" record, is the trail tamper-evident? | Finance control |
| TBD-07 | Does doctor prescription flow into pharmacy sale and lab/radiology orders automatically? | Core clinical workflow not demonstrated |
| TBD-08 | Doctor share rules: percentage/fixed, per service, settlement cycle? | Accounts correctness |
| TBD-09 | What is "Partners" in this system? | Unexplained menu |
| TBD-10 | Exact report catalogue for daily/accounts/HR reports? | "Accurate reports" is not a specification |
| TBD-11 | Required integrations: WhatsApp API type, SMS, payment gateway, analyser, PACS/DICOM, HL7/FHIR? | Scope and cost |
| TBD-12 | Pricing/licensing model to benchmark against? Live site shows no price (old search snippet PKR 48,000 + PKR 3,000/month is unverified and must not be used as fact). | Commercial comparison |

## 8. Traceability

| Source | Requirements captured |
|---|---|
| Hospital Software Complete Demo (5:00) | FR-SYS-001–003, 007–011; FR-REC-001–009, 011; FR-LAB-002, 010–011; FR-RAD-001–004; FR-PHA-004–006; FR-ACC-001–002, 004; FR-OPD-004; FR-IPD-002 |
| Pharmacy Software Demo (3:00, animated) | FR-PHA-001–003, 007–010 |
| Aesthetic Clinic Software Demo (2:56) | FR-SYS-006; FR-OPD-001; FR-AES-001–003, 005 |
| Laboratory Software Demo (3:27) | FR-SYS-004–005; FR-LAB-001, 003–009 |
| Website module/feature/FAQ text (claims) | FR-SYS-013–015; FR-REC-012; FR-OPD-002–003; FR-IPD-001–003; FR-RAD-005; FR-PHA-011; FR-AES-004; FR-ACC-003, 005; FR-RPT-001–003 |

## 9. Verification note

Each D-evidence requirement can be verified by replaying the named demo video segment. Each C-evidence requirement must be verified by a live demo or vendor document before it is treated as a real capability. No requirement in this list was verified by logging into the product; no account was created and no form was submitted.

## 10. Approval gate

This list is ready for Muhammad's review. Next step options: (1) compare against his own E-Hospital SRS and produce a gap list, (2) accept/reject/reprioritise IDs, (3) expand accepted IDs into a full SRS section with acceptance criteria. No implementation is authorised by this document.
