"""Real PostgreSQL + HTTP contract tests for Phase 3.6 laboratory QC (LAB-010).

Requires the database at DATABASE_URL to be at Alembic head and seeded with the
synthetic Phase 1/2/3 demo fixtures (scripts/seed/phase1_demo_seed.py). Every test
creates its own uniquely named synthetic rows so repeat runs do not collide.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from datetime import UTC, datetime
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
            cur.execute("SELECT 1 FROM ehospital.permissions WHERE code = 'lab:qc_manage'")
            if cur.fetchone() is None:
                pytest.skip("Demo seed is required for Phase 3.6 HTTP integration tests")
    return value


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _clean_synthetic_qc(dsn: str) -> Generator[None, None, None]:
    """Keep repeated runs deterministic on a reused synthetic test database."""
    delete_sql = "DELETE FROM ehospital.lab_qc_records WHERE control_lot LIKE 'SYN-LOT-%'"
    with psycopg.connect(dsn) as conn:
        conn.execute(delete_sql)
        conn.commit()
    yield
    with psycopg.connect(dsn) as conn:
        conn.execute(delete_sql)
        conn.commit()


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
            "full_name": f"PG-QC Patient {suffix}",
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
            "visit_no": f"V-QC-{suffix}",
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
                    "value_numeric": 7.4,
                    "unit": "10^9/L",
                    "abnormal_flag": "NORMAL",
                    "comment": "synthetic qc run",
                }
            ],
        },
        headers=headers,
    )
    assert result.status_code == 201, result.text
    lab_result_id = str(result.json()["lab_result_id"])
    submitted = client.post(
        f"/api/v1/lab/results/{lab_result_id}/submit",
        json={"version": 1},
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    return lab_result_id, order_item_id, parameter_id


def _lab_test_id(dsn: str) -> str:
    return str(
        scalar(dsn, "SELECT lab_test_id FROM ehospital.lab_tests WHERE code = 'SYN-E2E-CBC'")
    )


def _record_qc(
    client: TestClient,
    headers: dict[str, str],
    lab_test_id: str,
    *,
    observed_value: float,
    tag: str,
) -> dict[str, object]:
    response = client.post(
        "/api/v1/lab/qc",
        json={
            "lab_test_id": lab_test_id,
            "analyzer_code": "SYN-ANALYZER-1",
            "control_lot": f"SYN-LOT-{tag}",
            "qc_date": datetime.now(UTC).date().isoformat(),
            "expected_value": 7.0,
            "accepted_min": 6.0,
            "accepted_max": 8.0,
            "observed_value": observed_value,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _verify(client: TestClient, headers: dict[str, str], lab_result_id: str):
    return client.post(
        f"/api/v1/lab/results/{lab_result_id}/verify",
        json={"version": 2},
        headers=headers,
    )


@pytest.mark.integration
def test_qc_gate_blocks_verification_until_resolved_or_overridden(
    client: TestClient, dsn: str
) -> None:
    admin = login(client, "demo.admin")
    lab_test_id = _lab_test_id(dsn)
    tag = uuid4().hex[:8]

    # In-range QC does not block verification ("where applicable").
    in_range_result, _, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)
    in_range = _record_qc(client, admin, lab_test_id, observed_value=7.1, tag=f"in-{tag}")
    assert in_range["status"] == "IN_RANGE"
    assert in_range["version"] == 1
    assert in_range["hospital_id"] and in_range["branch_id"] == BRANCH_MAIN
    assert _verify(client, admin, in_range_result).status_code == 200

    # Out-of-range QC blocks verification with the stable 409 CONFLICT envelope.
    blocked_result, _, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)
    out_of_range = _record_qc(client, admin, lab_test_id, observed_value=9.9, tag=f"oor-{tag}")
    qc_id = str(out_of_range["qc_record_id"])
    assert out_of_range["status"] == "OUT_OF_RANGE"

    listed = client.get("/api/v1/lab/qc", params={"lab_test_id": lab_test_id}, headers=admin)
    assert listed.status_code == 200, listed.text
    assert any(item["qc_record_id"] == qc_id for item in listed.json())
    fetched = client.get(f"/api/v1/lab/qc/{qc_id}", headers=admin)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["status"] == "OUT_OF_RANGE"

    blocked = _verify(client, admin, blocked_result)
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "CONFLICT"
    assert blocked.json()["message"]
    assert blocked.json()["correlation_id"]

    # Resolving with a mandatory note unblocks verification.
    resolved = client.post(
        f"/api/v1/lab/qc/{qc_id}/resolve",
        json={"version": 1, "resolution_note": "Synthetic reagent replacement and repeat QC"},
        headers=admin,
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "RESOLVED"
    assert resolved.json()["version"] == 2
    assert resolved.json()["resolved_by"] and resolved.json()["resolved_at"]
    assert _verify(client, admin, blocked_result).status_code == 200

    # Manager override with a mandatory reason also unblocks verification.
    override_result, _, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)
    override_qc = _record_qc(client, admin, lab_test_id, observed_value=10.4, tag=f"ovr-{tag}")
    override_id = str(override_qc["qc_record_id"])
    blocked = _verify(client, admin, override_result)
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "CONFLICT"

    overridden = client.post(
        f"/api/v1/lab/qc/{override_id}/override",
        json={"version": 1, "override_reason": "Synthetic manager documented risk acceptance"},
        headers=admin,
    )
    assert overridden.status_code == 200, overridden.text
    assert overridden.json()["status"] == "OVERRIDDEN"
    assert overridden.json()["version"] == 2
    assert overridden.json()["overridden_by"] and overridden.json()["overridden_at"]
    assert _verify(client, admin, override_result).status_code == 200

    # Append-only, hash-chained audit trail for record, resolve and override.
    audit_rows = fetch_all(
        dsn,
        "SELECT action, entity_id, correlation_id, reason, prev_hash, row_hash "
        "FROM ehospital.audit_logs WHERE entity_id IN (CAST(%s AS uuid), CAST(%s AS uuid)) "
        "AND LEFT(action, 7) = 'lab:qc:' ORDER BY occurred_at, audit_id",
        (qc_id, override_id),
    )
    assert [r[0] for r in audit_rows].count("lab:qc:record") == 2
    assert [r[0] for r in audit_rows].count("lab:qc:resolve") == 1
    assert [r[0] for r in audit_rows].count("lab:qc:override") == 1
    assert all(str(r[1]) in {qc_id, override_id} for r in audit_rows)
    assert all(r[3] for r in audit_rows if r[0] in {"lab:qc:resolve", "lab:qc:override"})
    assert all(r[4] and r[5] for r in audit_rows)


@pytest.mark.integration
def test_qc_status_optimistic_locking_and_validation(client: TestClient, dsn: str) -> None:
    admin = login(client, "demo.admin")
    lab_test_id = _lab_test_id(dsn)
    tag = uuid4().hex[:8]

    record = _record_qc(client, admin, lab_test_id, observed_value=9.5, tag=f"state-{tag}")
    qc_id = str(record["qc_record_id"])

    # Duplicate daily run for the same analyzer/test/lot is rejected.
    payload = {
        "lab_test_id": lab_test_id,
        "analyzer_code": "SYN-ANALYZER-1",
        "control_lot": f"SYN-LOT-state-{tag}",
        "qc_date": record["qc_date"],
        "expected_value": 7.0,
        "accepted_min": 6.0,
        "accepted_max": 8.0,
        "observed_value": 7.0,
    }
    duplicate = client.post("/api/v1/lab/qc", json=payload, headers=admin)
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["code"] == "CONFLICT"

    # Blank reason/note is rejected by request validation.
    blank = client.post(
        f"/api/v1/lab/qc/{qc_id}/resolve",
        json={"version": 1, "resolution_note": "   "},
        headers=admin,
    )
    assert blank.status_code == 422, blank.text
    assert blank.json()["code"] == "VALIDATION_ERROR"

    # Stale version is rejected with the stable CONFLICT envelope.
    stale = client.post(
        f"/api/v1/lab/qc/{qc_id}/resolve",
        json={"version": 9, "resolution_note": "Synthetic stale attempt"},
        headers=admin,
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["code"] == "CONFLICT"
    assert stale.json()["correlation_id"]

    # In-range records cannot be resolved or overridden.
    in_range = _record_qc(client, admin, lab_test_id, observed_value=7.0, tag=f"ir-{tag}")
    in_range_id = str(in_range["qc_record_id"])
    wrong_status = client.post(
        f"/api/v1/lab/qc/{in_range_id}/resolve",
        json={"version": 1, "resolution_note": "Synthetic invalid transition"},
        headers=admin,
    )
    assert wrong_status.status_code == 422, wrong_status.text
    assert wrong_status.json()["code"] == "VALIDATION_ERROR"

    assert (
        client.post(
            f"/api/v1/lab/qc/{qc_id}/resolve",
            json={"version": 1, "resolution_note": "Synthetic resolution"},
            headers=admin,
        ).status_code
        == 200
    )
    # Terminal state cannot be overridden or resolved again.
    terminal = client.post(
        f"/api/v1/lab/qc/{qc_id}/override",
        json={"version": 2, "override_reason": "Synthetic invalid transition"},
        headers=admin,
    )
    assert terminal.status_code == 422
    assert terminal.json()["code"] == "VALIDATION_ERROR"
    stale_override = client.post(
        f"/api/v1/lab/qc/{qc_id}/override",
        json={"version": 1, "override_reason": "Synthetic stale override"},
        headers=admin,
    )
    assert stale_override.status_code == 409
    assert stale_override.json()["code"] == "CONFLICT"


@pytest.mark.integration
def test_qc_rbac_and_branch_isolation(client: TestClient, dsn: str) -> None:
    admin = login(client, "demo.admin")
    doctor = login(client, "demo.doctor")
    reception = login(client, "demo.reception")
    auditor = login(client, "demo.auditor")
    lab_test_id = _lab_test_id(dsn)
    tag = uuid4().hex[:8]

    # Doctor holds lab:qc_read only; reception/auditor have no QC permissions.
    denied = client.post(
        "/api/v1/lab/qc",
        json={
            "lab_test_id": lab_test_id,
            "analyzer_code": "SYN-ANALYZER-1",
            "control_lot": f"SYN-LOT-rbac-{tag}",
            "qc_date": datetime.now(UTC).date().isoformat(),
            "expected_value": 7.0,
            "accepted_min": 6.0,
            "accepted_max": 8.0,
            "observed_value": 9.9,
        },
        headers=doctor,
    )
    assert denied.status_code == 403, denied.text
    assert denied.json()["code"] == "FORBIDDEN"
    assert client.get("/api/v1/lab/qc", headers=reception).status_code == 403
    assert client.get("/api/v1/lab/qc", headers=auditor).status_code == 403

    main_qc = _record_qc(client, admin, lab_test_id, observed_value=9.9, tag=f"main-{tag}")
    main_id = str(main_qc["qc_record_id"])
    assert client.get(f"/api/v1/lab/qc/{main_id}", headers=doctor).status_code == 200

    # Annex-branch admin with the same role cannot see or mutate main-branch QC.
    suffix = uuid4().hex[:8]
    annex_user = f"syn.qc.annex.{suffix}"
    created_user = client.post(
        "/api/v1/users",
        json={
            "username": annex_user,
            "email": f"{annex_user}@synthetic.invalid",
            "full_name": "Synthetic Annex QC Officer",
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

    assert client.get(f"/api/v1/lab/qc/{main_id}", headers=annex).status_code == 404
    assert (
        client.post(
            f"/api/v1/lab/qc/{main_id}/resolve",
            json={"version": 1, "resolution_note": "Synthetic cross-branch attempt"},
            headers=annex,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/lab/qc/{main_id}/override",
            json={"version": 1, "override_reason": "Synthetic cross-branch attempt"},
            headers=annex,
        ).status_code
        == 404
    )
    assert main_id not in {
        item["qc_record_id"] for item in client.get("/api/v1/lab/qc", headers=annex).json()
    }

    annex_qc = _record_qc(client, annex, lab_test_id, observed_value=9.8, tag=f"annex-{tag}")
    assert annex_qc["branch_id"] == BRANCH_ANNEX
    assert (
        scalar(
            dsn,
            "SELECT branch_id::text FROM ehospital.lab_qc_records "
            "WHERE qc_record_id = CAST(%s AS uuid)",
            (annex_qc["qc_record_id"],),
        )
        == BRANCH_ANNEX
    )

    # Clear the main-branch out-of-range QC; annex-only QC must not block main verification.
    assert (
        client.post(
            f"/api/v1/lab/qc/{main_id}/resolve",
            json={"version": 1, "resolution_note": "Synthetic main resolution"},
            headers=admin,
        ).status_code
        == 200
    )
    main_result, _, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)
    assert _verify(client, admin, main_result).status_code == 200
    main_ids = {item["qc_record_id"] for item in client.get("/api/v1/lab/qc", headers=admin).json()}
    assert annex_qc["qc_record_id"] not in main_ids
