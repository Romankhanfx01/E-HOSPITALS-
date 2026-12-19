# Phase 0 — Status and Gate Evidence Pack

Doc: EHP-PHASE-001 §4 / AGENTS.md §10 FIRST TASK. Prepared 18 Dec 2026.
Status: **Gate decisions recorded 18 Dec 2026 (user).** Sub-phase 1.1 authorised.
Formal named-role signatures on the source documents are still to be collected.

## 1. Scope and sub-phases done

| Item | Evidence |
| --- | --- |
| Read all source documents | `docs/00-index.md` lists all 12 files in `docs/source/` |
| Repo instruction installed | `AGENTS.md` at root (copy of `source-docs/AGENTS.md.md`); originals kept in `source-docs/`, working copies in `docs/source/` |
| Document index | `docs/00-index.md` |
| Open decisions register | `docs/open-questions.md` (17 baseline TBDs, 12 V4 TBDs, 11 findings) |
| Traceability scaffold | `docs/traceability/matrix.csv` (96 R1 requirement IDs, provisional mappings) |
| Phase state | `docs/phases/current.md` |
| QA readiness | `docs/qa/phase-0-test-readiness.md` |
| Phase 1 BDD skeletons | 11 backend + 2 browser `.feature` files, all tagged `@phase-1` |
| ADRs raised | `docs/adr/004-auth-model.md`, `005-tbd-numbering.md`, `006-pharmacy-grn-model.md`, `007-pharmacy-pos-interim-payment.md` |

## 2. Requirement IDs covered

None implemented. Matrix seeded with all 96 R1 requirement IDs from SRS §3.2
(RBAC 4, AUTH 10, ADM 4, REC 8, OPD 10, LAB 12, PHAR 12, RAD 9, BILL 9,
INV 4, PORT 3, NOTIF 4, RPT 3, AUD 4) plus 140 V4 IDs recorded as out of R1.
PORT-001..003 are Phase 2 and are marked as such in the matrix.

## 3. Tables and migrations

None created. `docs/source/E-Hospital-PostgreSQL-Database-Schema-v1.0.sql` is the
intended Alembic baseline `0001`. Gap analysis: 16 ERD R1 tables missing, plus
session/refresh-token storage; see finding F-04 in `docs/open-questions.md`.

## 4. Endpoints

None implemented. The representative list in SRS §3.1.3 is the starting contract.

## 5. Screens

None implemented. 37 R1 screens are inventoried in EHP-UX-001 §4; use `@screen XXX-NN`
headers when built in their phase.

## 6. Tests and coverage

No executable tests yet — a QA readiness report and Phase 1 feature skeletons exist.
Coverage gates to meet: domain + application ≥ 90%, backend overall ≥ 80%,
frontend feature logic ≥ 80% (EHP-STACK-001 §10, EHP-QA-001 §5).

## 7. Open ADRs / TBDs

| Item | Owner | Gate |
| --- | --- | --- |
| TBD-01 hosting + RPO/RTO | Hospital Admin + IT | Phase 1 |
| TBD-03 hardware/network inventory | IT Manager | Phase 1 |
| TBD-06 MRN format | Hospital Admin | Phase 1 |
| ADR-006 pharmacy GRN model | **Resolved** — two models (18 Dec 2026) | Phase 4 |
| ADR-007 pharmacy POS interim payment | **Resolved** — tagged interim receipts (18 Dec 2026) | Phase 4 |
| Stack approval (SRS §3.4) | **Resolved** — v1.1 approved incl. BDD tooling (18 Dec 2026) | Phase 0 |

Full register: `docs/open-questions.md`.

## 8. Known gaps

- SRS version-label inconsistency (F-03).
- QA citation drift to SRS §12.2 for R1 gates (F-07).
- Authority-list mismatch between EHP-QA-001 §1 and AGENTS.md §1 (F-08).
- Stack v1.1 update needed for BDD tooling (F-09).
- Branch scoping is required even though multi-branch operation is Phase 2 (F-10).

## 9. Gate evidence and sign-off

| Role | Name | Signature | Date |
| --- | --- | --- | --- |
| Hospital Administrator | | | |
| Medical Director | | | |
| Accounts Head | | | |
| IT / Security Owner | | | |
| Product Sponsor / Stack approver | | | |
| User (in-session decision on all Phase 0 blockers) | — | Recorded | 18 Dec 2026 |

**Next action:** sub-phase 1.1 — Repo & tooling exactly as
EHP-PHASE-001 §5 (uv + pnpm, ruff, mypy strict, ESLint/Prettier, import-linter,
pre-commit, GitHub Actions, Docker Compose, health endpoints, Alembic baseline 0001).
Stop here until signed.
