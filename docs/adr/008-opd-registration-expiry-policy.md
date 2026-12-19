# ADR-008: OPD Doctor Registration-Expiry Policy

- **Status:** Accepted
- **Date:** 2026-12-19
- **Scope:** Phase 2 OPD / TBD-05

## Decision

A doctor whose registration is expired may retain and manage appointments, but may not finalize a consultation or prescription. An authorized administrator may override the block only by supplying a mandatory reason. The override is audited with actor, timestamp, doctor, consultation and reason.

## Rationale

This prevents new clinical finalization by an expired registration while avoiding silent loss of already-booked patients. The finalization use case re-checks the registration immediately before commit.

## Consequences

- Booking is not blocked solely by registration expiry.
- Finalization requires a current registration or an audited administrator override.
- Client-side warnings are informative only; server-side enforcement is authoritative.
