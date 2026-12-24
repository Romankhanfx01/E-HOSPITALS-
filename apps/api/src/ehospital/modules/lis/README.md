# Laboratory Information System (LIS) module — Phase 3.1 catalogue

**Owned tables:** `ehospital.lab_tests`, `ehospital.lab_profiles`, `ehospital.lab_profile_items`,
`ehospital.lab_parameters`, `ehospital.reference_ranges`, `ehospital.lab_catalogue_imports`.

**Requirement IDs:** `LAB-001` (SRS §3.2.6), EHP-PHASE-001 §7 step 3.1.

**Permissions:** `lab:catalogue_read`, `lab:catalogue_manage`, `lab:catalogue_approve`.

**Design contracts:**
- Every catalogue record is scoped to `actor.hospital_id`; cross-hospital IDs return `NOT_FOUND` (404).
- Pricing is authoritative via `ehospital.service_catalog` (`service_id`); the catalogue never stores its own price.
- LOINC codes are validated as `NNNNN-N` where mapped.
- Reference ranges are effective-dated, age/sex-banded and versioned: creating a new active range closes the previous active band (`effective_to = effective_from - 1 day`) inside the same transaction, preserving history for report-time range display.
- Staged imports are stored as validated JSON and take effect only after department-head sign-off (`departments.head_user_id == actor.user_id`), by a different user than the stager, with a non-blank approval note. Approval applies the staged entries atomically.
- Optimistic locking via `version` on test and profile updates and on import approval/rejection; no hard deletes (deactivate only).
- All mutations are written to the append-only audit log with before/after snapshots.

**Out of scope for 3.1:** orders, samples, barcodes, results, verification, critical values, PDF reports, QC, analyzer interfaces.
