# Phase 5 — Radiology SRS (RAD-001…005)

**Status:** APPROVED BY HUMAN OWNER (2026-12-25) — backend vertical slice implemented and verified; see `docs/approvals/phases-1-5-human-approval-record.md`. FR-RAD-004 partial refunds, FR-RAD-002 doctor/date filters, FR-RAD-003 invoice/print/add-view/WhatsApp endpoints, and frontend RAD-01…05 remain deferred/unimplemented (TBD-06).
**Phase:** 5 (Radiology)
**SRS IDs:** FR-RAD-001…005
**Priority:** P1 (RAD-001–003), P2 (RAD-004–005)
**Evidence:** D (demo), C (claimed)

## Scope
Radiology module for X-Ray and ultrasound test entry, listing, reporting, and refund management. No PACS/DICOM in Release 1.

## Requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-RAD-001 | Radiology staff shall create a test patient / radiology test entry | P1 |
| FR-RAD-002 | List radiology records with search by report/patient/doctor/MR and date filters, pagination | P1 |
| FR-RAD-003 | Each record supports invoice, print, report, add-view, refund, WhatsApp, delete actions | P1 |
| FR-RAD-004 | Partial refunds, marked as audited (audit-trail depth TBD-06) | P2 |
| FR-RAD-005 | X-Ray and ultrasound report entry (no PACS/DICOM) | P2 |

## Non-Functional
- Hospital/branch tenancy, RBAC, auditability, optimistic locking, no hard deletes
- Synthetic data only, no live WhatsApp gateway (recorded PENDING)
- Substitution/generic not applicable