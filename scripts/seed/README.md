# Seed data

Synthetic data only. Never seed real patient data, in any environment.

## Phase 1 deterministic demo seed

`phase1_demo_seed.py` creates a small, repeatable fixture for the Phase 1 demo
and QA evidence: one hospital, two branches (MAIN / ANNEX), four role-separated
users, three patients (one in ANNEX to prove branch isolation) and synthetic
consents/care relationships. Every identifier is derived from a fixed UUID5
namespace, so re-running the seed is idempotent.

Run after `alembic upgrade head`:

```bash
DATABASE_URL="postgresql+psycopg://ehospital:ehospital@localhost:5432/ehospital" \
  uv run --project apps/api python scripts/seed/phase1_demo_seed.py
```

Demo credentials (synthetic): `demo.admin`, `demo.reception`, `demo.doctor`,
`demo.auditor` — all with password `DemoPass123!`. Change these before any
non-demo use.

QA uses the ANNEX patient to verify that a MAIN-branch user receives `NOT_FOUND`
on read/write/IDOR attempts, and the auditor role to verify read-only audit
access plus segregation of duties on merge and role assignment.
