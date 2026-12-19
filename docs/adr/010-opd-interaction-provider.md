# ADR-010: OPD Drug-Interaction Provider Boundary

- **Status:** Accepted
- **Date:** 2026-12-19
- **Scope:** Phase 2 OPD / TBD-08

## Decision

Drug-interaction checking is exposed through a provider port. Phase 2 always performs local allergy and duplicate-therapy checks. If no licensed interaction provider is configured or available, the result is explicitly `not_checked` and is shown to the prescriber; the system must never represent that state as a passed interaction check.

## Consequences

- Prescription safety remains useful without an unlicensed interaction database.
- Provider availability and limitation state are testable and visible.
- Adding a licensed provider later does not require changing prescription domain rules.
