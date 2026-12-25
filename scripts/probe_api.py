"""Live API smoke probe for the E-Hospital demo stack.

Read-only and negative checks only: no records are created or modified.
Run against the demo API (default http://127.0.0.1:8000) with the synthetic
demo credentials from scripts/seed/phase1_demo_seed.py.

Usage:
  uv run --project apps/api python scripts/probe_api.py

Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

BASE_URL = os.environ.get("PROBE_BASE_URL", "http://127.0.0.1:8000")
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "DemoPass123!")


def request(
    method: str,
    path: str,
    token: str | None = None,
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE_URL + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            return exc.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}


def login(username: str) -> str:
    status, body = request(
        "POST",
        "/api/v1/auth/login",
        body={"username_or_email": username, "password": DEMO_PASSWORD},
    )
    if status != 200 or "access_token" not in body:
        raise SystemExit(f"login failed for {username}: {status} {body}")
    return str(body["access_token"])


def check(
    name: str,
    method: str,
    path: str,
    token: str | None,
    expected: tuple[int, ...],
    body: dict[str, Any] | None = None,
    predicate=None,
) -> bool:
    status, payload = request(method, path, token=token, body=body)
    ok = status in expected
    detail = ""
    if ok and predicate is not None:
        ok = bool(predicate(payload))
        if not ok:
            detail = " (predicate failed)"
    if not ok:
        detail = f" status={status} body={json.dumps(payload)[:200]}"
    print(f"{'PASS' if ok else 'FAIL'}  {name}{detail}")
    return ok


def main() -> int:
    admin = login("demo.admin")
    reception = login("demo.reception")
    doctor = login("demo.doctor")

    results: list[bool] = []

    results.append(
        check(
            "health/live",
            "GET",
            "/health/live",
            None,
            (200,),
            predicate=lambda p: p.get("status") == "ok",
        )
    )
    results.append(check("health/ready", "GET", "/health/ready", admin, (200,)))

    results.append(
        check(
            "login demo.admin",
            "POST",
            "/api/v1/auth/login",
            None,
            (200,),
            body={"username_or_email": "demo.admin", "password": DEMO_PASSWORD},
        )
    )
    results.append(
        check(
            "login demo.reception",
            "POST",
            "/api/v1/auth/login",
            None,
            (200,),
            body={"username_or_email": "demo.reception", "password": DEMO_PASSWORD},
        )
    )
    results.append(
        check(
            "login demo.doctor",
            "POST",
            "/api/v1/auth/login",
            None,
            (200,),
            body={"username_or_email": "demo.doctor", "password": DEMO_PASSWORD},
        )
    )
    results.append(
        check(
            "login wrong password is rejected with envelope",
            "POST",
            "/api/v1/auth/login",
            None,
            (401,),
            body={"username_or_email": "demo.admin", "password": "WrongPass123!"},
            predicate=lambda p: (
                p.get("code") == "AUTHENTICATION_FAILED" and "correlation_id" in p
            ),
        )
    )
    results.append(
        check(
            "login missing fields is rejected",
            "POST",
            "/api/v1/auth/login",
            None,
            (422,),
            body={"username_or_email": "demo.admin"},
        )
    )
    results.append(
        check("users/me without token", "GET", "/api/v1/auth/me", None, (401,))
    )
    results.append(
        check(
            "users/me as admin",
            "GET",
            "/api/v1/auth/me",
            admin,
            (200,),
            predicate=lambda p: p.get("username") == "demo.admin",
        )
    )

    for name, path in [
        ("hospital profile", "/api/v1/organization/hospital"),
        ("branches", "/api/v1/organization/branches"),
        ("departments", "/api/v1/organization/departments"),
        ("services", "/api/v1/organization/services"),
        ("staff", "/api/v1/organization/staff"),
        ("doctors", "/api/v1/organization/doctors"),
        ("users", "/api/v1/users"),
        ("roles", "/api/v1/roles"),
        ("permissions", "/api/v1/permissions"),
    ]:
        results.append(check(name, "GET", path, admin, (200,)))

    status, search = request("GET", "/api/v1/patients/search?q=a&limit=5", token=admin)
    patients_ok = status == 200 and bool(search.get("items"))
    print(f"{'PASS' if patients_ok else 'FAIL'}  patient search returns rows")
    results.append(patients_ok)
    if not patients_ok:
        print(f"       status={status} body={json.dumps(search)[:300]}")
        return 1

    patient_id = search["items"][0]["id"]
    results.append(
        check("patient detail", "GET", f"/api/v1/patients/{patient_id}", admin, (200,))
    )
    results.append(
        check(
            "patient timeline",
            "GET",
            f"/api/v1/patients/{patient_id}/timeline",
            admin,
            (200,),
        )
    )
    results.append(
        check(
            "reception appointments",
            "GET",
            "/api/v1/reception/appointments",
            reception,
            (200,),
        )
    )
    results.append(
        check(
            "appointments forbidden for doctor (RBAC)",
            "GET",
            "/api/v1/reception/appointments",
            doctor,
            (403,),
            predicate=lambda p: p.get("code") == "FORBIDDEN" and "correlation_id" in p,
        )
    )
    results.append(
        check("reception queue", "GET", "/api/v1/reception/queue", admin, (200,))
    )
    results.append(
        check("medicines catalogue", "GET", "/api/v1/medicines", admin, (200,))
    )
    results.append(
        check("lab tests catalogue", "GET", "/api/v1/lab/tests", admin, (200,))
    )
    results.append(
        check("lab parameters", "GET", "/api/v1/lab/parameters", admin, (200,))
    )
    results.append(
        check("lab reports list", "GET", "/api/v1/lab/reports", admin, (200,))
    )

    results.append(
        check(
            "unknown route returns 404 envelope",
            "GET",
            "/api/v1/does-not-exist",
            admin,
            (404,),
            predicate=lambda p: "correlation_id" in p,
        )
    )
    results.append(
        check(
            "invalid patient id is rejected with envelope",
            "GET",
            "/api/v1/patients/not-a-uuid",
            admin,
            (
                422,
                404,
            ),
            predicate=lambda p: "correlation_id" in p,
        )
    )

    passed = sum(results)
    total = len(results)
    print(f"\n{passed}/{total} checks passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
