"""Provision the synthetic Phase 3 laboratory catalogue through the HTTP API.

The Phase 1 demo seed creates the lab department but not the test/parameter/
reference-range catalogue. Phase 3 integration tests need a known catalogue
entry (SYN-E2E-CBC / WBC with range 4.0-11.0) to bootstrap results, so it is
provisioned once per run using the real catalogue endpoints. Missing pieces
are created; existing ones are reused so repeated runs stay idempotent.
"""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

LAB_TEST_CODE = "SYN-E2E-CBC"
PARAMETER_CODE = "WBC"
REFERENCE_RANGE_LOW = 4.0
REFERENCE_RANGE_HIGH = 11.0


def _admin_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "demo.admin", "password": "DemoPass123!"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _items(payload: object) -> list[dict[str, object]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("items"), list):
        return payload["items"]
    raise AssertionError(f"unexpected catalogue payload: {payload!r}"[:500])


def ensure_lab_catalogue(client: TestClient) -> tuple[str, str]:
    """Return (lab_test_id, parameter_id), creating them when absent."""
    headers = _admin_headers(client)

    tests = _items(client.get("/api/v1/lab/tests", headers=headers).json())
    test = next((t for t in tests if t.get("code") == LAB_TEST_CODE), None)
    if test is None:
        created = client.post(
            "/api/v1/lab/tests",
            json={
                "code": LAB_TEST_CODE,
                "name": "Complete Blood Count",
                "category": "HEMATOLOGY",
                "loinc_code": "26452-3",
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        test = created.json()
    lab_test_id = str(test["id"])

    parameters = _items(
        client.get(f"/api/v1/lab/parameters?lab_test_id={lab_test_id}", headers=headers).json()
    )
    parameter = next((p for p in parameters if p.get("code") == PARAMETER_CODE), None)
    if parameter is None:
        created = client.post(
            "/api/v1/lab/parameters",
            json={
                "lab_test_id": lab_test_id,
                "code": PARAMETER_CODE,
                "name": "White Blood Cell Count",
                "data_type": "NUMERIC",
                "unit": "10^9/L",
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        parameter = created.json()
    parameter_id = str(parameter["id"])

    on_date = date.today().isoformat()
    ranges = _items(
        client.get(
            f"/api/v1/lab/reference-ranges?parameter_id={parameter_id}&on_date={on_date}",
            headers=headers,
        ).json()
    )
    if not ranges:
        created = client.post(
            "/api/v1/lab/reference-ranges",
            json={
                "parameter_id": parameter_id,
                "effective_from": on_date,
                "low_value": REFERENCE_RANGE_LOW,
                "high_value": REFERENCE_RANGE_HIGH,
                "sex": "ANY",
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text

    return lab_test_id, parameter_id
