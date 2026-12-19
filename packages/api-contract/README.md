# API contract

`openapi.json` is generated from the FastAPI code by `uv run python scripts/export_openapi.py`
and committed. `scripts/check_openapi.py` fails if it is stale.

`src/generated/api.d.ts` is generated from that file with
`pnpm --dir apps/web generate:api`. Never hand-write API types or fetch calls in the frontend:
use `ApiClient` from this package.
