# Patient & Reception (sub-phase 1.6)

Backend-only patient identity module. It owns registration, MRN allocation,
search/duplicates, demographics, guardian consent, care-relationship scoping,
break-glass access and governed merges. UI screens (`REC-01` etc.) are out of
scope here.

## Layers

`api → application → infrastructure → domain`. `domain/` is pure Python.
Cross-module traffic uses `identity/contracts.py` (`ActingUser`) and this
module's `contracts.py`. Tenant scope always comes from the token's
`hospital_id` — never from a request body.

## Owned tables (migration `0005`)

| Table | Purpose |
| --- | --- |
| `patients` | Tenant-scoped identity; encrypted CNIC, keyed search hash, last4 only |
| `mrn_sequences` | Per-hospital, per-year atomic MRN counter (`SELECT … FOR UPDATE`) |
| `patient_identifiers` | Old MRNs stay resolvable after a merge |
| `patient_consents` | Treatment/SMS/WhatsApp/data-sharing flags with date + capturer |
| `care_relationships` | Doctor ↔ patient assignment for scope checks |
| `break_glass_events` | Reasoned, 1–60 minute access windows |
| `patient_merges` | Merge ledger (survivor/merged MRN, reason, approvers) |

## MRN (TBD-06)

`CODE-YYYY-NNNNNN`: a hospital code, the four-digit year, a five-digit sequence
and one mod-10 weighted check digit over `year + sequence + hospital code`.
The code is derived from the first four hex characters of the tenant UUID.
MRNs are never reused; a merged MRN becomes an alias pointing at the survivor.

## Permissions

`patient:write` registers and updates; `patient:read` searches/views;
`patient:emergency` creates a temporary unknown patient; `patient:merge`
**plus** `organization:manage` approve a merge (two distinct codes model dual
approval); `patient:break_glass` allows a reasoned, time-limited exception when
no care relationship exists. Every denial is audit-logged before the 403.

## Audit

Append-only via `AuditWriter`. Audit payloads carry identifiers, versions and
changed *field names* only — patient names, addresses, CNIC and mobile digits
never enter audit logs.

## Deferred

- No clinical, appointment, billing or notification integration; those modules
  consume `Patient`, `PatientAccessService` and the contracts file later.
- No UI/E2E work, no patient portal, no document scan/OCR.
- PostgreSQL-only guarantees (encryption-at-rest, append-only audit trigger,
  concurrent MRN allocation) are covered by integration tests; local unit/API
  tests use synthetic in-memory doubles.
