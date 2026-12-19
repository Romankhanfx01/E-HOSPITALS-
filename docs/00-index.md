# E-Hospital — Document Index

Repo-root instruction: `AGENTS.md` (copy of `source-docs/AGENTS.md.md`, EHP-AGENT-PROMPT v1.0).
Original documents: `source-docs/` (untouched). Read-only working sources: `docs/source/`.
Everything else in `docs/` is live project state.

## Authority order (AGENTS.md §1)

| Rank | File in `docs/source/` | Controls |
| --- | --- | --- |
| 1 | `E-Hospital-SRS-v4_0-Enterprise-Expansion.docx` | Requirement IDs, acceptance criteria, business rules, design constraints (§3.4), TBD log (§5.3), phases (§5.1) |
| 2 | `E-Hospital-PRD-v1_0-Aligned-with-SRS-v4_0.docx` | Scope, journeys (§6), cross-module rules (§9), release boundaries |
| 3 | `E-Hospital-Software-Architecture-Document-SAD-v1_0.docx` | Module ownership, outbox, API/security/reliability standards |
| 4 | `E-Hospital-ERD-Data-Model-v1_0.docx` | Entities, keys, relationships, naming |
| 5 | `E-Hospital-PostgreSQL-Database-Schema-v1_0.sql` | Physical starter schema = Alembic baseline `0001`; incomplete vs ERD |
| 6 | `E-Hospital-UI-UX-Specification-v1_0.docx` | Screen IDs (REC-01 etc.), shell, interaction rules |
| 7 | `E-Hospital-Technology-Stack-Document (EHP-STACK-001 v1_0).docx` | Tools, folder structure, tooling rules |
| 8 | `E-Hospital — Phased Delivery Plan (EHP-PHASE-001 v1_0).docx` | Phase order, sub-phases, gates, cross-phase dependencies |
| 9 | `E-Hospital — QA, TDD and BDD Test Strategy (EHP-QA-001 v1_0).docx` | Test levels, TDD/BDD rules, per-phase QA plan, defect gates |
| 10 | `E-Hospital-Clickable-UI-Prototype-v1_0.html` + `E-Hospital-Prototype-Readme-v1_0.txt` | **Visual language only.** Simulated data and logic; never copy into production |

Conflict rule: higher rank wins. If ambiguous, choose the safer interpretation
(patient safety > data integrity > security > financial control > convenience),
write an ADR in `docs/adr/`, add a line to `docs/open-questions.md`, and report it.

## Current state

| Item | Location |
| --- | --- |
| Current phase / sub-phase / gate | `docs/phases/current.md` |
| Phase 0 gate evidence and readiness report | `docs/phases/phase-0-status.md` |
| QA readiness report | `docs/qa/phase-0-test-readiness.md` |
| Phase 1 BDD feature skeletons | `apps/api/tests/features/**/*.feature`, `apps/web/e2e/features/**/*.feature` |
| Requirement traceability | `docs/traceability/matrix.csv` |
| Open decisions and document findings | `docs/open-questions.md` |
| Architecture / conflict decisions | `docs/adr/` |

Status at creation: **Phase 0 readiness artifacts prepared — awaiting human sign-off.**
No application code, migrations or endpoints exist yet. Sub-phase 1.1 starts only after sign-off.

## Startup protocol (AGENTS.md §3, abbreviated)

1. Read `AGENTS.md`, this index, `docs/phases/current.md`, `docs/open-questions.md`, newest ADRs.
2. Identify phase, sub-phase and gate from EHP-PHASE-001; read that phase's QA plan (EHP-QA-001 §7).
3. Read only the SRS/PRD/ERD/UX sections for that sub-phase, in full.
4. Add the requirement IDs to `docs/traceability/matrix.csv` **before** coding.
5. Resolve any blocking TBD via the conflict rule; never decide or block silently.
6. State a short plan, then execute: BDD first → TDD domain/application → infrastructure → API → security → frontend → E2E → `make check` → QA handoff → docs → commit.

## Known gaps (summary; details in `docs/open-questions.md`)

- Pre-Phase-1 TBDs: TBD-01 (hosting, RPO/RTO), TBD-03 (hardware inventory), TBD-06 (MRN format); Stack approval (SRS §3.4).
- Two ADR decisions required: pharmacy GRN model, pharmacy POS interim payment.
- Auth model: SAD §8 vs SRS §3.4/AUTH-005 → SRS wins (JWT + rotating refresh).
- TBD numbering: SAD/ERD/UI/Stack use TBD-10 for tax/FBR; SRS uses TBD-13 → SRS wins.
- Starter SQL is missing 16 ERD R1 tables plus session/refresh-token storage.
- SRS file carries contradictory version labels (v2.0/v3.0 end statements, v4.0 filename).
