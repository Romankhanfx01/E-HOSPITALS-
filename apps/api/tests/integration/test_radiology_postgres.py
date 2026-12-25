"""Real PostgreSQL + HTTP contract tests for Phase 5 Radiology (RAD-001..005).

Requires DATABASE_URL at Alembic head (0032) with synthetic Phase 1 demo fixtures.
Every test creates its own uniquely named synthetic records.
"""

from __future__ import annotations

import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from ehospital.main import create_app


def _dsn() -> str | None:
    url = os.environ.get("DATABASE_URL") or os.environ.get("EHOSPITAL_DATABASE_URL")
    if not url:
        return None
    return url.replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture()
def dsn() -> str:
    value = _dsn()
    if value is None:
        pytest.skip("DATABASE_URL is required for PostgreSQL integration tests")
    with psycopg.connect(value) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM ehospital.permissions WHERE code = 'radiology:read'")
            if cur.fetchone() is None:
                pytest.skip("Phase 5 seed is required for radiology HTTP integration tests")
    return value


@pytest.fixture()
def client(dsn: str) -> TestClient:
    return TestClient(create_app())


def login(client: TestClient, username: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": username, "password": "DemoPass123!"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _fixture_ids(dsn: str) -> tuple[str, str]:
    with psycopg.connect(dsn) as conn:
        hospital_id, branch_id = conn.execute(
            "SELECT hospital_id, branch_id FROM ehospital.users WHERE username = 'demo.admin'"
        ).fetchone()
        patient_id = conn.execute(
            "SELECT patient_id FROM ehospital.patients "
            "WHERE hospital_id = %s AND branch_id = %s LIMIT 1",
            (hospital_id, branch_id),
        ).fetchone()[0]
        doctor_id = conn.execute(
            "SELECT doctor_id FROM ehospital.doctors WHERE hospital_id = %s LIMIT 1",
            (hospital_id,),
        ).fetchone()[0]
    return str(patient_id), str(doctor_id)


def test_radiology_routes_require_auth(client: TestClient) -> None:
    for method, path in [
        ("GET", "/api/v1/radiology/records"),
        ("POST", "/api/v1/radiology/records"),
    ]:
        resp = client.request(method, path)
        assert resp.status_code in (401, 403), (method, path, resp.status_code)


def test_rbac_permissions(client: TestClient, dsn: str) -> None:
    admin = login(client, "demo.admin")
    doctor = login(client, "demo.doctor")
    reception = login(client, "demo.reception")
    auditor = login(client, "demo.auditor")

    assert client.get("/api/v1/radiology/records", headers=admin).status_code == 200
    assert client.get("/api/v1/radiology/records", headers=doctor).status_code == 200
    assert client.get("/api/v1/radiology/records", headers=reception).status_code == 403
    assert client.get("/api/v1/radiology/records", headers=auditor).status_code == 403

    patient_id, doctor_id = _fixture_ids(dsn)
    payload = {
        "patient_id": patient_id,
        "doctor_id": doctor_id,
        "test_type": "XRAY",
        "test_name": f"SYN-RBAC-{uuid4().hex[:8]}",
    }
    assert client.post("/api/v1/radiology/records", json=payload, headers=doctor).status_code == 403
    assert client.post("/api/v1/radiology/records", json=payload, headers=admin).status_code == 201


def test_invalid_test_type_returns_structured_error(client: TestClient, dsn: str) -> None:
    admin = login(client, "demo.admin")
    patient_id, _ = _fixture_ids(dsn)
    resp = client.post(
        "/api/v1/radiology/records",
        json={
            "patient_id": patient_id,
            "test_type": "CT_SCAN",
            "test_name": "SYN-INVALID-TEST",
        },
        headers=admin,
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "RAD_INVALID_TEST_TYPE"
    assert body["correlation_id"]


def test_record_lifecycle_audit_and_soft_delete(client: TestClient, dsn: str) -> None:
    admin = login(client, "demo.admin")
    patient_id, doctor_id = _fixture_ids(dsn)
    tag = f"SYN-RAD-{uuid4().hex[:8]}"

    created = client.post(
        "/api/v1/radiology/records",
        json={
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "test_type": "ULTRASOUND",
            "test_name": tag,
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    record = created.json()
    rid = record["radiology_id"]
    assert record["status"] == "PENDING"
    assert record["version"] == 1
    assert record["deleted_at"] is None

    listed = client.get("/api/v1/radiology/records", params={"search": tag}, headers=admin)
    assert listed.status_code == 200
    assert any(item["radiology_id"] == rid for item in listed.json()["items"])

    fetched = client.get(f"/api/v1/radiology/records/{rid}", headers=admin)
    assert fetched.status_code == 200
    assert fetched.json()["test_name"] == tag

    # Stale version rejected.
    stale = client.post(
        f"/api/v1/radiology/records/{rid}/report",
        json={"report_text": "SYN stale report", "expected_version": 99},
        headers=admin,
    )
    assert stale.status_code == 409
    assert stale.json()["code"]

    reported = client.post(
        f"/api/v1/radiology/records/{rid}/report",
        json={"report_text": "SYN normal study", "expected_version": 1},
        headers=admin,
    )
    assert reported.status_code == 200, reported.text
    assert reported.json()["status"] == "REPORTED"
    assert reported.json()["version"] == 2
    assert reported.json()["report_text"] == "SYN normal study"

    # Reporting an already-reported record is a conflict.
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/report",
            json={"report_text": "SYN second report", "expected_version": 2},
            headers=admin,
        ).status_code
        == 409
    )

    refunded = client.post(
        f"/api/v1/radiology/records/{rid}/refund",
        json={"expected_version": 2},
        headers=admin,
    )
    assert refunded.status_code == 200, refunded.text
    assert refunded.json()["status"] == "REFUNDED"
    assert refunded.json()["version"] == 3

    # Refunding twice is a conflict.
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/refund",
            json={"expected_version": 3},
            headers=admin,
        ).status_code
        == 409
    )

    deleted = client.post(
        f"/api/v1/radiology/records/{rid}/delete",
        json={"expected_version": 3},
        headers=admin,
    )
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted"] is True
    assert deleted.json()["version"] == 4

    # Soft delete: row gone from API, retained in DB with deletion metadata.
    assert client.get(f"/api/v1/radiology/records/{rid}", headers=admin).status_code == 404
    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT status, deleted_at, deleted_by FROM ehospital.radiology_records "
            "WHERE radiology_id = %s",
            (rid,),
        ).fetchone()
        assert row is not None
        assert row[0] == "REFUNDED"
        assert row[1] is not None
        assert row[2] is not None

        actions = [
            r[0]
            for r in conn.execute(
                "SELECT action FROM ehospital.audit_logs "
                "WHERE entity_id = %s ORDER BY occurred_at, audit_id",
                (rid,),
            ).fetchall()
        ]
    assert actions == [
        "radiology:record_create",
        "radiology:record_report",
        "radiology:record_refund",
        "radiology:record_soft_delete",
    ]


def test_openapi_includes_radiology_paths(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/radiology/records" in paths
    assert "/api/v1/radiology/records/{radiology_id}/report" in paths
