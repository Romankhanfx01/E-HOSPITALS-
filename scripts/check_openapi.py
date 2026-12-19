"""Fail if the committed OpenAPI contract is stale."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ehospital.main import app

ROOT = Path(__file__).resolve().parents[1]
COMMITTED = ROOT / "packages" / "api-contract" / "openapi.json"


def main() -> int:
    if not COMMITTED.exists():
        print(f"Missing contract: {COMMITTED}")
        return 1
    committed = json.loads(COMMITTED.read_text(encoding="utf-8"))
    generated = app.openapi()
    if committed != generated:
        print("OpenAPI drift detected — run 'make openapi' and commit the result.")
        return 1
    print("OpenAPI contract is consistent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
