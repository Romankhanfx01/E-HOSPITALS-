"""Real PostgreSQL + HTTP contract tests for Phase 3.5 laboratory critical values.

Requires the database at DATABASE_URL to be at Alembic head and seeded with the
synthetic Phase 1/2/3 demo fixtures (scripts/seed/phase1_demo_seed.py). Every test
creates its own uniquely named synthetic rows so repeat runs do not collide.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from uuid import UUID, uuid4, uuid5

import psycopg
import pytest
from fastapi.testclient import TestClient
from lab_catalogue import ensure_lab_catalogue

from ehospital.main import create_app

NS = UUID("5f2a1c8e-9d74-4f0b-a1c2-6e5d4b3a2f10")
BRANCH_MAIN = str(uuid5(NS, "branch:main"))
BRANCH_ANNEX = str(uuid5(NS, "branch:annex"))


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
            cur.execute("SELECT 1 FROM ehospital.permissions WHERE code = 'lab:critical_manage'")
            if cur.fetchone() is None:
                pytest.skip("Demo seed is required for Phase 3.5 HTTP integration tests")
    return value


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    with TestClient(create_app()) as test_client:
        yield test_client


def login(client: TestClient, username: str, password: str = "DemoPass123!") -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def fetch_all(dsn: str, sql: str, params: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())


def scalar(dsn: str, sql: str, params: tuple[object, ...] = ()) -> object:
    rows = fetch_all(dsn, sql, params)
    assert rows, f"expected at least one row for: {sql}"
    return rows[0][0]


def _bootstrap_result(
    client: TestClient, dsn: str, headers: dict[str, str], branch_id: str
) -> tuple[str, str, str]:
    """Create synthetic patient -> visit -> lab order -> lab result; return ids."""
    ensure_lab_catalogue(client)
    suffix = uuid4().hex[:10]
    lab_test_id = str(
        scalar(dsn, "SELECT lab_test_id FROM ehospital.lab_tests WHERE code = 'SYN-E2E-CBC'")
    )
    parameter_id = str(
        scalar(dsn, "SELECT parameter_id FROM ehospital.lab_parameters WHERE code = 'WBC'")
    )

    patient = client.post(
        "/api/v1/patients/",
        json={
            "branch_id": branch_id,
            "full_name": f"PG-CV Patient {suffix}",
            "gender": "F",
            "date_of_birth": "1990-01-01",
        },
        headers=headers,
    )
    assert patient.status_code == 201, patient.text
    patient_id = patient.json()["id"]

    visit = client.post(
        "/api/v1/reception/visits",
        json={
            "patient_id": patient_id,
            "visit_no": f"V-CV-{suffix}",
            "visit_type": "OPD",
        },
        headers=headers,
    )
    assert visit.status_code == 201, visit.text
    visit_id = visit.json()["id"]

    order = client.post(
        "/api/v1/lab/orders",
        json={"visit_id": visit_id, "priority": "STAT", "test_ids": [lab_test_id]},
        headers=headers,
    )
    assert order.status_code == 201, order.text
    order_item_id = order.json()["items"][0]["lab_order_item_id"]

    result = client.post(
        "/api/v1/lab/results",
        json={
            "lab_order_item_id": order_item_id,
            "items": [
                {
                    "parameter_id": parameter_id,
                    "value_numeric": 1.2,
                    "unit": "10^9/L",
                    "abnormal_flag": "LOW",
                    "comment": "synthetic criticalValue",
                }
            ],
        },
        headers=headers,
    )
    assert result.status_code == 201, result.text
    return str(result.json()["lab_result_id"]), order_item_id, parameter_id


def _create_critical(
    client: TestClient,
    headers: dict[str, str],
    lab_result_id: str,
    order_item_id: str,
    parameter_id: str,
):
    return client.post(
        "/api/v1/lab/critical",
        params={
            "lab_result_id": lab_result_id,
            "lab_order_item_id": order_item_id,
            "parameter_id": parameter_id,
            "value_numeric": 1.2,
            "unit": "10^9/L",
        },
        headers=headers,
    )


@pytest.mark.integration
def test_critical_value_lifecycle_and_hash_chained_audit(client: TestClient, dsn: str) -> None:
    admin = login(client, "demo.admin")
    lab_result_id, order_item_id, parameter_id = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    created = _create_critical(client, admin, lab_result_id, order_item_id, parameter_id)
    assert created.status_code == 201, created.text
    body = created.json()
    cid = body["critical_value_id"]
    assert body["status"] == "UNACKNOWLEDGED"
    assert body["version"] == 1
    assert body["lab_result_id"] == lab_result_id
    assert body["lab_order_item_id"] == order_item_id
    assert body["parameter_id"] == parameter_id
    assert body["value_numeric"] == 1.2
    assert body["unit"] == "10^9/L"

    listed = client.get("/api/v1/lab/critical/unacknowledged", headers=admin)
    assert listed.status_code == 200, listed.text
    assert any(item["critical_value_id"] == cid for item in listed.json())

    fetched = client.get(f"/api/v1/lab/critical/{cid}", headers=admin)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["status"] == "UNACKNOWLEDGED"

    acknowledged = client.post(
        f"/api/v1/lab/critical/{cid}/acknowledge",
        json={"version": 1, "acknowledged_note": "Synthetic clinician notified"},
        headers=admin,
    )
    assert acknowledged.status_code == 200, acknowledged.text
    ack_body = acknowledged.json()
    assert ack_body["status"] == "ACKNOWLEDGED"
    assert ack_body["version"] == 2
    assert ack_body["acknowledged_by"]
    assert ack_body["acknowledged_at"]
    assert ack_body["acknowledged_note"] == "Synthetic clinician notified"

    listed = client.get("/api/v1/lab/critical/unacknowledged", headers=admin)
    assert not any(item["critical_value_id"] == cid for item in listed.json())

    resolved = client.post(
        f"/api/v1/lab/critical/{cid}/resolve",
        json={"version": 2, "resolved_note": "Synthetic clinical action completed"},
        headers=admin,
    )
    assert resolved.status_code == 200, resolved.text
    res_body = resolved.json()
    assert res_body["status"] == "RESOLVED"
    assert res_body["version"] == 3
    assert res_body["resolved_by"]
    assert res_body["resolved_at"]
    assert res_body["resolved_note"] == "Synthetic clinical action completed"

    # Append-only, hash-chained audit trail for all three state transitions.
    audit_rows = fetch_all(
        dsn,
        "SELECT action, entity_id, correlation_id, reason, prev_hash, row_hash "
        "FROM ehospital.audit_logs WHERE entity_id = CAST(%s AS uuid) "
        "ORDER BY occurred_at, audit_id",
        (cid,),
    )
    assert [r[0] for r in audit_rows] == [
        "lab:critical:create",
        "lab:critical:acknowledge",
        "lab:critical:resolve",
    ]
    assert all(str(r[1]) == cid for r in audit_rows)
    assert len({r[2] for r in audit_rows}) == 3
    assert all(r[4] and r[5] for r in audit_rows)
    assert audit_rows[2][3] == "Synthetic clinical action completed"


@pytest.mark.integration
def test_critical_value_status_and_optimistic_locking(client: TestClient, dsn: str) -> None:
    admin = login(client, "demo.admin")
    lab_result_id, order_item_id, parameter_id = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    created = _create_critical(client, admin, lab_result_id, order_item_id, parameter_id)
    assert created.status_code == 201, created.text
    cid = created.json()["critical_value_id"]

    # Cannot resolve before acknowledging.
    bad_resolve = client.post(
        f"/api/v1/lab/critical/{cid}/resolve", json={"version": 1}, headers=admin
    )
    assert bad_resolve.status_code == 422, bad_resolve.text
    assert bad_resolve.json()["code"] == "VALIDATION_ERROR"
    assert bad_resolve.json()["message"]
    assert bad_resolve.json()["correlation_id"]

    # Stale version is rejected with a stable CONFLICT envelope.
    stale = client.post(
        f"/api/v1/lab/critical/{cid}/acknowledge", json={"version": 9}, headers=admin
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["code"] == "CONFLICT"
    assert stale.json()["message"]
    assert stale.json()["correlation_id"]

    assert (
        client.post(
            f"/api/v1/lab/critical/{cid}/acknowledge", json={"version": 1}, headers=admin
        ).status_code
        == 200
    )

    # Cannot acknowledge twice.
    double_ack = client.post(
        f"/api/v1/lab/critical/{cid}/acknowledge", json={"version": 2}, headers=admin
    )
    assert double_ack.status_code == 422
    assert double_ack.json()["code"] == "VALIDATION_ERROR"

    # Cannot resolve with a stale version.
    stale_resolve = client.post(
        f"/api/v1/lab/critical/{cid}/resolve", json={"version": 1}, headers=admin
    )
    assert stale_resolve.status_code == 409
    assert stale_resolve.json()["code"] == "CONFLICT"

    assert (
        client.post(
            f"/api/v1/lab/critical/{cid}/resolve", json={"version": 2}, headers=admin
        ).status_code
        == 200
    )

    # Terminal state cannot be acknowledged or resolved again.
    terminal = client.post(
        f"/api/v1/lab/critical/{cid}/resolve", json={"version": 3}, headers=admin
    )
    assert terminal.status_code == 422
    assert terminal.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.integration
def test_critical_value_rbac_and_branch_isolation(client: TestClient, dsn: str) -> None:
    admin = login(client, "demo.admin")
    doctor = login(client, "demo.doctor")
    reception = login(client, "demo.reception")
    auditor = login(client, "demo.auditor")
    lab_result_id, order_item_id, parameter_id = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    # Doctor cannot create (no lab:critical_manage); reception/auditor cannot read.
    denied = _create_critical(client, doctor, lab_result_id, order_item_id, parameter_id)
    assert denied.status_code == 403, denied.text
    assert denied.json()["code"] == "FORBIDDEN"
    assert client.get("/api/v1/lab/critical/unacknowledged", headers=reception).status_code == 403
    assert client.get("/api/v1/lab/critical/unacknowledged", headers=auditor).status_code == 403

    created = _create_critical(client, admin, lab_result_id, order_item_id, parameter_id)
    assert created.status_code == 201, created.text
    cid = created.json()["critical_value_id"]

    # Doctor holds lab:critical_read + lab:critical_acknowledge.
    assert client.get(f"/api/v1/lab/critical/{cid}", headers=doctor).status_code == 200
    assert (
        client.post(
            f"/api/v1/lab/critical/{cid}/acknowledge",
            json={"version": 1, "acknowledged_note": "Synthetic doctor acknowledgement"},
            headers=doctor,
        ).status_code
        == 200
    )

    # Create an annex-branch admin with the same role and a distinct tenant scope.
    suffix = uuid4().hex[:8]
    annex_user = f"syn.critical.annex.{suffix}"
    created_user = client.post(
        "/api/v1/users",
        json={
            "username": annex_user,
            "email": f"{annex_user}@synthetic.invalid",
            "full_name": "Synthetic Annex Critical Officer",
            "password": "DemoPass123!",
            "branch_id": BRANCH_ANNEX,
            "roles": ["demo_admin"],
        },
        headers=admin,
    )
    assert created_user.status_code == 201, created_user.text
    annex_initial = login(client, annex_user)
    changed = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "DemoPass123!", "new_password": "Synthetic-Annex-2026!"},
        headers=annex_initial,
    )
    assert changed.status_code == 200, changed.text
    annex = login(client, annex_user, "Synthetic-Annex-2026!")

    annex_result_id, annex_order_item_id, annex_parameter_id = _bootstrap_result(
        client, dsn, annex, BRANCH_ANNEX
    )
    annex_created = _create_critical(
        client, annex, annex_result_id, annex_order_item_id, annex_parameter_id
    )
    assert annex_created.status_code == 201, annex_created.text
    annex_cid = annex_created.json()["critical_value_id"]
    assert annex_created.json()["branch_id"] == BRANCH_ANNEX

    # Cross-branch reads and mutations are invisible / rejected.
    assert client.get(f"/api/v1/lab/critical/{cid}", headers=annex).status_code == 404
    assert (
        client.post(
            f"/api/v1/lab/critical/{cid}/acknowledge", json={"version": 2}, headers=annex
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/lab/critical/{annex_cid}", headers=admin).status_code == 404
    assert (
        client.post(
            f"/api/v1/lab/critical/{annex_cid}/acknowledge", json={"version": 1}, headers=admin
        ).status_code
        == 404
    )
    main_unack = {
        item["critical_value_id"]
        for item in client.get("/api/v1/lab/critical/unacknowledged", headers=admin).json()
    }
    annex_unack = {
        item["critical_value_id"]
        for item in client.get("/api/v1/lab/critical/unacknowledged", headers=annex).json()
    }
    assert annex_cid not in main_unack
    assert cid not in annex_unack
    assert annex_cid in annex_unack

    # Verify tenant columns on disk.
    assert (
        scalar(
            dsn,
            "SELECT branch_id::text FROM ehospital.lab_critical_values "
            "WHERE critical_value_id = CAST(%s AS uuid)",
            (annex_cid,),
        )
        == BRANCH_ANNEX
    )
