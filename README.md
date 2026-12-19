# E-Hospital

Hospital Information System — Release 1 (OPD-centric MVP). Modular monolith with
FastAPI + PostgreSQL + React. See `AGENTS.md` before making any change.

- Original source documents: `source-docs/` (untouched)
- Working document copies: `docs/source/`
- Live project state: `docs/` (index, phase status, ADRs, QA, traceability)
- Backend: `apps/api/` · Frontend: `apps/web/` · API contract: `packages/api-contract/`
- Infrastructure: `infra/` · Scripts: `scripts/`

Current status: Phase 1, sub-phase 1.1 (repo & tooling). See `docs/phases/current.md`.

## Development

Copy `.env.example` to `.env` before running the API locally. `DATABASE_URL` and
`MINIO_ACCESS_KEY` have no source defaults; production also requires `SECRET_KEY` and
`MINIO_SECRET_KEY`.

```bash
make install     # install backend and frontend dependencies (creates lockfiles)
make dev         # start PostgreSQL, Redis, MinIO, Mailpit and the API
make check       # lint, types, architecture, unit/integration, contract, BDD, security
```

No real patient data in development or tests — synthetic data only.
