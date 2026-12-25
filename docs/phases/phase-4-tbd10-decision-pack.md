# Phase 4 — TBD-10 Generic Substitution Decision Pack (Draft)

**Status:** **OPEN — NO DECISION RECORDED.** Prepared for named human decision by **Medical Director + Pharmacy Manager**. This is analysis, not an approval or an ADR.

## Source and conflict

- `docs/open-questions.md` TBD-10: "Generic substitution policy — No substitution without approved policy and consent" (Owner: Medical Director + Pharmacy Mgr; needed before Phase 4).
- `E-Hospital-SRS-v4.0` / PRD `PHAR-005`: "Generic substitution only per hospital policy and patient/doctor consent rule (TBD-10); substitution recorded on dispensing record."
- `EHP-QA-001` / PRD §6.4: substitution recorded on dispensing record.
- ADR-005: SRS TBD numbering wins (TBD-10 = generic substitution, not tax/FBR).
- `EHP-PHASE-001 §15`: decisions required before Phase 4 = TBD-10, pharmacy GRN model (ADR-006 resolved), POS interim payment (ADR-007 resolved).

## What is blocked

Only PHAR-005 substitution execution and its consent UI. Slices 4.1, 4.2, 4.3 (without substitution), 4.4, 4.5, and 4.6 can be designed and built against ADR-006 and ADR-007 independently. Until a human decision is recorded, `phase-4-design.md` specifies `substitution_enabled = false` by default.

## Options for the named owners

| Option | Policy rule | Consent rule | Risk / impact |
|---|---|---|---|
| A — No substitution in R1 (Recommended interim) | Dispense exactly the prescribed generic/brand; substitution disabled | Not applicable | Safest clinical boundary; PHAR-005 remains `NOT IMPLEMENTED` with documented limitation until policy exists; no patient consent UI needed |
| B — Pharmacist substitution with explicit consent | Allowed only from an approved hospital substitution list (same generic, strength, form, route) | Patient OR prescriber consent recorded before dispense; recorded on `dispensing_items` | Requires approved list source, consent workflow, audit, and UAT cases; moderate clinical and usability risk |
| C — Prescriber-approved substitution only | Pharmacist may not switch without prescriber approval; substitution captured as a new/validated prescription | Prescriber approval recorded | Avoids patient-consent ambiguity; slower dispensing and extra prescriber workload |

## Required fields in the eventual human decision record

- Decision (A / B / C or other explicit policy), named approvers, roles, date, reviewed revision.
- If B or C: authoritative substitution list owner, approval path, consent wording (English/Urdu as needed), override and audit rules, and UAT scenarios.
- Recorded in `docs/open-questions.md` and a new accepted ADR (not this draft).

## Nothing claimed here

No policy, consent rule, substitution list, or clinical approval is assumed or fabricated. Until the record above exists, Phase 4 code must not expose generic substitution.
