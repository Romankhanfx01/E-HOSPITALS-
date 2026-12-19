# ADR-005 — TBD numbering authority

Status: **Accepted — human decision recorded 18 Dec 2026**. Owner: Document owner.
Raises: open-questions F-02; EHP-STACK-001 §13 finding 3.

## Context

SRS §5.3 defines TBD-10 = generic substitution policy and TBD-13 = tax/FBR applicability.
SAD §13, ERD §9, UI/UX §14 and Stack §13 use TBD-10 for tax/FBR. Two different decisions
would otherwise be tracked under one ID.

## Decision

**SRS §5.3 numbering is authoritative** for all R1 TBDs. Tax/FBR is TBD-13 (needed before
Phase 6); generic substitution is TBD-10 (needed before Phase 4).

## Consequences

- `docs/open-questions.md` uses SRS IDs exclusively.
- SAD, ERD, UX and Stack documents should be corrected to reference TBD-13 for tax/FBR.
- No code impact; traceability and QA references remain stable.
- V4 decisions keep their own V4-TBD-xx numbering from SRS §13.
