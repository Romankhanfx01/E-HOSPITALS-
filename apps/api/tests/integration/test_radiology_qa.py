"""Phase 5 Radiology QA suite: negative, tenancy, pagination and audit checks.

Runs against real PostgreSQL at Alembic head (0032) with synthetic demo fixtures.
Every test creates uniquely tagged synthetic rows and never hard-deletes app rows.
"""

from __future__ import annotations

import os
from typing import Any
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
        row = conn.execute(
            "SELECT 1 FROM ehospital.permissions WHERE code = 'radiology:read'"
        ).fetchone()
        if row is None:
            pytest.skip("Phase 5 seed is required for radiology QA tests")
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
    return {
        "Authorization": f"Bearer {response.json()['access_token']}",
        "X-Correlation-ID": str(uuid4()),
    }


def _one(cursor: Any) -> tuple[Any, ...]:
    row: tuple[Any, ...] | None = cursor.fetchone()
    assert row is not None
    return row


def _user_id(dsn: str, username: str) -> str:
    with psycopg.connect(dsn) as conn:
        return str(
            _one(
                conn.execute("SELECT user_id FROM ehospital.users WHERE username = %s", (username,))
            )[0]
        )


def tenant_ids(dsn: str) -> dict[str, str]:
    with psycopg.connect(dsn) as conn:
        hospital_id, branch_id = _one(
            conn.execute(
                "SELECT hospital_id, branch_id FROM ehospital.users WHERE username = 'demo.admin'"
            )
        )
        patient = _one(
            conn.execute(
                "SELECT patient_id, full_name FROM ehospital.patients "
                "WHERE hospital_id = %s AND branch_id = %s AND deceased_at IS NULL "
                "AND status NOT IN ('MERGED', 'DEACTIVATED', 'DECEASED') LIMIT 1",
                (hospital_id, branch_id),
            )
        )
        doctor_id = _one(
            conn.execute(
                "SELECT doctor_id FROM ehospital.doctors "
                "WHERE hospital_id = %s AND status = 'ACTIVE' LIMIT 1",
                (hospital_id,),
            )
        )[0]
        other_hospital_id, other_branch_id = _one(
            conn.execute(
                "SELECT hospital_id, branch_id FROM ehospital.users "
                "WHERE hospital_id <> %s LIMIT 1",
                (hospital_id,),
            )
        )
        other_patient_id = _one(
            conn.execute(
                "SELECT patient_id FROM ehospital.patients WHERE hospital_id <> %s LIMIT 1",
                (hospital_id,),
            )
        )[0]
        staff_id = _one(
            conn.execute(
                "SELECT staff_id FROM ehospital.doctors WHERE doctor_id = %s", (doctor_id,)
            )
        )[0]
    return {
        "hospital_id": str(hospital_id),
        "branch_id": str(branch_id),
        "patient_id": str(patient[0]),
        "patient_name": str(patient[1]),
        "doctor_id": str(doctor_id),
        "staff_id": str(staff_id),
        "other_hospital_id": str(other_hospital_id),
        "other_branch_id": str(other_branch_id),
        "other_patient_id": str(other_patient_id),
    }


def create_record(
    client: TestClient,
    headers: dict[str, str],
    patient_id: str,
    test_name: str,
    *,
    test_type: str = "XRAY",
    doctor_id: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "patient_id": patient_id,
        "test_type": test_type,
        "test_name": test_name,
    }
    if doctor_id is not None:
        payload["doctor_id"] = doctor_id
    resp = client.post("/api/v1/radiology/records", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def assert_envelope(resp: Any, headers: dict[str, str]) -> dict[str, str]:
    body: dict[str, str] = resp.json()
    assert set(body) == {"code", "message", "correlation_id"}, body
    assert body["code"]
    assert body["message"]
    assert body["correlation_id"] == headers["X-Correlation-ID"]
    assert resp.headers.get("X-Correlation-ID") == headers["X-Correlation-ID"]
    return body


def test_qa_rbac_per_route_matrix(client: TestClient, dsn: str) -> None:
    ids = tenant_ids(dsn)
    admin = login(client, "demo.admin")
    doctor = login(client, "demo.doctor")
    reception = login(client, "demo.reception")
    auditor = login(client, "demo.auditor")
    tag = f"SYN-QA-RBAC-{uuid4().hex[:8]}"
    record = create_record(client, admin, ids["patient_id"], tag)
    rid = record["radiology_id"]

    # Admin: all six routes authorized.
    assert client.get("/api/v1/radiology/records", headers=admin).status_code == 200
    assert client.get(f"/api/v1/radiology/records/{rid}", headers=admin).status_code == 200
    admin_report = client.post(
        f"/api/v1/radiology/records/{rid}/report",
        json={"report_text": "SYN QA doctor report", "expected_version": 1},
        headers=admin,
    )
    assert admin_report.status_code == 200, admin_report.text
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/refund",
            json={"expected_version": 2},
            headers=admin,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/delete",
            json={"expected_version": 3},
            headers=admin,
        ).status_code
        == 200
    )

    # Doctor: read + report only, no create / refund / delete.
    doctor_record = create_record(client, admin, ids["patient_id"], tag + "-DOC")
    drid = doctor_record["radiology_id"]
    assert client.get("/api/v1/radiology/records", headers=doctor).status_code == 200
    assert client.get(f"/api/v1/radiology/records/{drid}", headers=doctor).status_code == 200
    assert (
        client.post(
            f"/api/v1/radiology/records/{drid}/report",
            json={"report_text": "SYN QA doctor report", "expected_version": 1},
            headers=doctor,
        ).status_code
        == 200
    )
    for method, path, payload in [
        (
            "POST",
            "/api/v1/radiology/records",
            {"patient_id": ids["patient_id"], "test_type": "XRAY", "test_name": tag + "-BLOCKED"},
        ),
        ("POST", f"/api/v1/radiology/records/{drid}/refund", {"expected_version": 2}),
        ("POST", f"/api/v1/radiology/records/{drid}/delete", {"expected_version": 2}),
    ]:
        assert client.request(method, path, json=payload, headers=doctor).status_code == 403

    # Reception and auditor: all six routes denied.
    for user in (reception, auditor):
        assert client.get("/api/v1/radiology/records", headers=user).status_code == 403
        assert client.get(f"/api/v1/radiology/records/{drid}", headers=user).status_code == 403
        assert (
            client.post(
                f"/api/v1/radiology/records/{drid}/report",
                json={"report_text": "SYN blocked", "expected_version": 2},
                headers=user,
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/radiology/records/{drid}/refund",
                json={"expected_version": 2},
                headers=user,
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/radiology/records/{drid}/delete",
                json={"expected_version": 2},
                headers=user,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/radiology/records",
                json={
                    "patient_id": ids["patient_id"],
                    "test_type": "XRAY",
                    "test_name": tag + "-BLOCKED",
                },
                headers=user,
            ).status_code
            == 403
        )


@pytest.mark.parametrize(
    ("method", "path", "payload", "expected_code"),
    [
        ("GET", "/api/v1/radiology/records", None, "FORBIDDEN"),
        ("GET", "/api/v1/radiology/records?status=DONE", None, "RAD_INVALID_STATUS"),
        ("GET", "/api/v1/radiology/records?limit=0", None, "VALIDATION_ERROR"),
        ("GET", "/api/v1/radiology/records?limit=201", None, "VALIDATION_ERROR"),
        ("GET", "/api/v1/radiology/records?offset=-1", None, "VALIDATION_ERROR"),
        ("GET", f"/api/v1/radiology/records/{uuid4()}", None, "NOT_FOUND"),
        ("GET", "/api/v1/radiology/records/not-a-uuid", None, "VALIDATION_ERROR"),
        ("POST", "/api/v1/radiology/records", {"test_type": "CT"}, "VALIDATION_ERROR"),
        (
            "POST",
            f"/api/v1/radiology/records/{uuid4()}/report",
            {"report_text": "SYN", "expected_version": 0},
            "VALIDATION_ERROR",
        ),
        (
            "POST",
            f"/api/v1/radiology/records/{uuid4()}/report",
            {"report_text": "", "expected_version": 1},
            "VALIDATION_ERROR",
        ),
        (
            "POST",
            f"/api/v1/radiology/records/{uuid4()}/report",
            {"report_text": "S" * 10001, "expected_version": 1},
            "VALIDATION_ERROR",
        ),
        (
            "POST",
            f"/api/v1/radiology/records/{uuid4()}/refund",
            {"expected_version": 0},
            "VALIDATION_ERROR",
        ),
        (
            "POST",
            f"/api/v1/radiology/records/{uuid4()}/delete",
            {"expected_version": 0},
            "VALIDATION_ERROR",
        ),
    ],
)
def test_qa_error_envelope_and_correlation(
    client: TestClient,
    dsn: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    expected_code: str,
) -> None:
    assert dsn  # fixture enforces Phase 5 schema seed
    headers = login(client, "demo.reception" if expected_code == "FORBIDDEN" else "demo.admin")
    resp = client.request(method, path, json=payload, headers=headers)
    assert resp.status_code in (403, 404, 422), resp.text
    body = assert_envelope(resp, headers)
    assert body["code"] == expected_code, body


def test_qa_unauthenticated_and_stale_version_envelopes(client: TestClient, dsn: str) -> None:
    ids = tenant_ids(dsn)
    admin = login(client, "demo.admin")
    tag = f"SYN-QA-ERR-{uuid4().hex[:8]}"
    record = create_record(client, admin, ids["patient_id"], tag)
    rid = record["radiology_id"]

    unauth = {"X-Correlation-ID": str(uuid4())}
    for method, path in [
        ("GET", "/api/v1/radiology/records"),
        ("POST", "/api/v1/radiology/records"),
        ("GET", f"/api/v1/radiology/records/{rid}"),
        ("POST", f"/api/v1/radiology/records/{rid}/report"),
        ("POST", f"/api/v1/radiology/records/{rid}/refund"),
        ("POST", f"/api/v1/radiology/records/{rid}/delete"),
    ]:
        resp = client.request(method, path, headers=unauth)
        assert resp.status_code in (401, 403), (method, path, resp.status_code)
        assert_envelope(resp, unauth)

    stale = client.post(
        f"/api/v1/radiology/records/{rid}/report",
        json={"report_text": "SYN stale", "expected_version": 42},
        headers=admin,
    )
    assert stale.status_code == 409, stale.text
    assert assert_envelope(stale, admin)["code"] == "CONFLICT"


def test_qa_cross_tenant_patient_and_doctor_rejected(client: TestClient, dsn: str) -> None:
    ids = tenant_ids(dsn)
    admin = login(client, "demo.admin")
    tag = f"SYN-QA-TENANT-{uuid4().hex[:8]}"
    reg_no = f"SYN-QA-DOC-{uuid4().hex[:10]}"
    with psycopg.connect(dsn) as conn:
        other_staff_id = _one(
            conn.execute(
                "INSERT INTO ehospital.staff (hospital_id, branch_id, full_name) "
                "VALUES (%s, %s, 'Synthetic QA Other Hospital Doctor') RETURNING staff_id",
                (ids["other_hospital_id"], ids["other_branch_id"]),
            )
        )[0]
        other_doctor_id = _one(
            conn.execute(
                "INSERT INTO ehospital.doctors (staff_id, registration_no, hospital_id, branch_id) "
                "VALUES (%s, %s, %s, %s) RETURNING doctor_id",
                (other_staff_id, reg_no, ids["other_hospital_id"], ids["other_branch_id"]),
            )
        )[0]
        conn.commit()
    try:
        for label, extra in [
            ("patient", {"patient_id": ids["other_patient_id"]}),
            ("doctor", {"patient_id": ids["patient_id"], "doctor_id": str(other_doctor_id)}),
        ]:
            payload = {"test_type": "XRAY", "test_name": f"{tag}-{label}", **extra}
            resp = client.post("/api/v1/radiology/records", json=payload, headers=admin)
            assert resp.status_code == 404, (label, resp.text)
            assert assert_envelope(resp, admin)["code"] == "NOT_FOUND"

        listed = client.get("/api/v1/radiology/records", params={"search": tag}, headers=admin)
        assert listed.status_code == 200
        assert listed.json()["items"] == []
        assert listed.json()["total"] == 0
    finally:
        with psycopg.connect(dsn) as conn:
            conn.execute("DELETE FROM ehospital.doctors WHERE doctor_id = %s", (other_doctor_id,))
            conn.execute("DELETE FROM ehospital.staff WHERE staff_id = %s", (other_staff_id,))
            conn.commit()


def test_qa_cross_tenant_record_is_invisible_and_immutable(client: TestClient, dsn: str) -> None:
    ids = tenant_ids(dsn)
    admin = login(client, "demo.admin")
    tag = f"SYN-QA-XREC-{uuid4().hex[:8]}"
    with psycopg.connect(dsn) as conn:
        other_user = _one(
            conn.execute(
                "SELECT user_id FROM ehospital.users WHERE hospital_id = %s LIMIT 1",
                (ids["other_hospital_id"],),
            )
        )[0]
        rid = _one(
            conn.execute(
                "INSERT INTO ehospital.radiology_records "
                "(hospital_id, branch_id, patient_id, test_type, test_name, created_by) "
                "VALUES (%s, %s, %s, 'XRAY', %s, %s) RETURNING radiology_id",
                (
                    ids["other_hospital_id"],
                    ids["other_branch_id"],
                    ids["other_patient_id"],
                    tag,
                    other_user,
                ),
            )
        )[0]
    try:
        for method, path, payload in [
            ("GET", f"/api/v1/radiology/records/{rid}", None),
            (
                "POST",
                f"/api/v1/radiology/records/{rid}/report",
                {"report_text": "SYN cross-tenant", "expected_version": 1},
            ),
            ("POST", f"/api/v1/radiology/records/{rid}/refund", {"expected_version": 1}),
            ("POST", f"/api/v1/radiology/records/{rid}/delete", {"expected_version": 1}),
        ]:
            resp = client.request(method, path, json=payload, headers=admin)
            assert resp.status_code == 404, (method, resp.text)
            assert assert_envelope(resp, admin)["code"] == "NOT_FOUND"
        listed = client.get("/api/v1/radiology/records", params={"search": tag}, headers=admin)
        assert listed.json()["items"] == []
        with psycopg.connect(dsn) as conn:
            row = conn.execute(
                "SELECT status, version, deleted_at FROM ehospital.radiology_records "
                "WHERE radiology_id = %s",
                (rid,),
            ).fetchone()
            assert row == ("PENDING", 1, None)
            audit_count = _one(
                conn.execute(
                    "SELECT count(*) FROM ehospital.audit_logs WHERE entity_id = %s", (rid,)
                )
            )[0]
            assert audit_count == 0
    finally:
        with psycopg.connect(dsn) as conn:
            conn.execute("DELETE FROM ehospital.radiology_records WHERE radiology_id = %s", (rid,))
            conn.commit()


def test_qa_pagination_total_and_deterministic_order(client: TestClient, dsn: str) -> None:
    ids = tenant_ids(dsn)
    admin = login(client, "demo.admin")
    tag = f"SYN-QA-PAGE-{uuid4().hex[:8]}"
    created_ids = [
        create_record(client, admin, ids["patient_id"], f"{tag}-{i}")["radiology_id"]
        for i in range(4)
    ]

    pages: list[str] = []
    for offset in (0, 2, 4):
        resp = client.get(
            "/api/v1/radiology/records",
            params={"search": tag, "limit": 2, "offset": offset},
            headers=admin,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["total"] == 4, body
        pages.extend(item["radiology_id"] for item in body["items"])
    assert len(pages) == 4
    assert len(set(pages)) == 4
    assert set(pages) == set(created_ids)

    full = client.get(
        "/api/v1/radiology/records", params={"search": tag, "limit": 50}, headers=admin
    ).json()
    assert [item["radiology_id"] for item in full["items"]] == pages

    with psycopg.connect(dsn) as conn:
        db_order = [
            str(r[0])
            for r in conn.execute(
                "SELECT radiology_id FROM ehospital.radiology_records "
                "WHERE test_name LIKE %s AND deleted_at IS NULL "
                "ORDER BY created_at DESC, radiology_id DESC",
                (f"{tag}-%",),
            ).fetchall()
        ]
    assert pages == db_order


def test_qa_search_single_row_per_mrn_and_filters(client: TestClient, dsn: str) -> None:
    ids = tenant_ids(dsn)
    admin = login(client, "demo.admin")
    tag = f"SYN-QA-SEARCH-{uuid4().hex[:8]}"
    first = create_record(client, admin, ids["patient_id"], f"{tag}- chest XRAY")
    report = client.post(
        f"/api/v1/radiology/records/{first['radiology_id']}/report",
        json={"report_text": f"SYN FINDING {tag} clear", "expected_version": 1},
        headers=admin,
    )
    assert report.status_code == 200, report.text
    second = create_record(
        client,
        admin,
        ids["patient_id"],
        f"{tag}- abdomen ultrasound",
        test_type="ULTRASOUND",
        doctor_id=ids["doctor_id"],
    )
    extra_mrn = f"SYN-MRN-{uuid4().hex[:10]}"
    with psycopg.connect(dsn) as conn:
        conn.execute(
            "INSERT INTO ehospital.patient_identifiers (patient_id, mrn) VALUES (%s, %s)",
            (ids["patient_id"], extra_mrn),
        )
        conn.commit()
    try:
        both = {first["radiology_id"], second["radiology_id"]}
        for term, expected in [
            (tag, both),
            (extra_mrn, both),
            (f"SYN FINDING {tag}", {first["radiology_id"]}),
            (ids["patient_name"], both),
            (f"{tag}- abdomen", {second["radiology_id"]}),
        ]:
            resp = client.get(
                "/api/v1/radiology/records",
                params={"search": term, "limit": 200},
                headers=admin,
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            returned = [item["radiology_id"] for item in body["items"]]
            assert len(returned) == len(set(returned)), (term, returned)
            assert len(returned) == min(body["total"], 200), (term, body)
            assert expected <= set(returned), (term, returned)

        for params, expected in [
            ({"status": "REPORTED", "search": tag}, {first["radiology_id"]}),
            ({"status": "PENDING", "search": tag}, {second["radiology_id"]}),
            (
                {"patient_id": ids["patient_id"], "search": tag},
                {first["radiology_id"], second["radiology_id"]},
            ),
            (
                {"branch_id": ids["branch_id"], "search": tag},
                {first["radiology_id"], second["radiology_id"]},
            ),
            ({"branch_id": ids["other_branch_id"], "search": tag}, set()),
            ({"status": "REFUNDED", "search": tag}, set()),
        ]:
            resp = client.get("/api/v1/radiology/records", params=params, headers=admin)
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert {item["radiology_id"] for item in body["items"]} == expected
            assert body["total"] == len(expected)
    finally:
        with psycopg.connect(dsn) as conn:
            conn.execute("DELETE FROM ehospital.patient_identifiers WHERE mrn = %s", (extra_mrn,))
            conn.commit()


def test_qa_status_transitions_and_soft_delete(client: TestClient, dsn: str) -> None:
    ids = tenant_ids(dsn)
    admin = login(client, "demo.admin")
    tag = f"SYN-QA-STATE-{uuid4().hex[:8]}"
    pending = create_record(client, admin, ids["patient_id"], tag + "-PENDING")
    pid = pending["radiology_id"]

    refund_pending = client.post(
        f"/api/v1/radiology/records/{pid}/refund",
        json={"expected_version": 1},
        headers=admin,
    )
    assert refund_pending.status_code == 200, refund_pending.text
    assert refund_pending.json()["status"] == "REFUNDED"
    assert refund_pending.json()["version"] == 2
    assert (
        client.post(
            f"/api/v1/radiology/records/{pid}/report",
            json={"report_text": "SYN late", "expected_version": 2},
            headers=admin,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/radiology/records/{pid}/refund",
            json={"expected_version": 2},
            headers=admin,
        ).status_code
        == 409
    )

    reported = create_record(client, admin, ids["patient_id"], tag + "-REPORTED")
    rid = reported["radiology_id"]
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/report",
            json={"report_text": "SYN first", "expected_version": 1},
            headers=admin,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/report",
            json={"report_text": "SYN second", "expected_version": 2},
            headers=admin,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/refund",
            json={"expected_version": 2},
            headers=admin,
        ).json()["status"]
        == "REFUNDED"
    )
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/delete",
            json={"expected_version": 2},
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
    assert deleted.json() == {
        "deleted": True,
        "radiology_id": rid,
        "version": 4,
    }
    for method, path, payload in [
        ("GET", f"/api/v1/radiology/records/{rid}", None),
        (
            "POST",
            f"/api/v1/radiology/records/{rid}/report",
            {"report_text": "SYN after delete", "expected_version": 4},
        ),
        ("POST", f"/api/v1/radiology/records/{rid}/refund", {"expected_version": 4}),
        ("POST", f"/api/v1/radiology/records/{rid}/delete", {"expected_version": 4}),
    ]:
        resp = client.request(method, path, json=payload, headers=admin)
        assert resp.status_code == 404, (method, resp.text)
    listed = client.get("/api/v1/radiology/records", params={"search": tag}, headers=admin)
    assert rid not in [item["radiology_id"] for item in listed.json()["items"]]
    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT status, version, deleted_at, deleted_by FROM ehospital.radiology_records "
            "WHERE radiology_id = %s",
            (rid,),
        ).fetchone()
        assert row is not None
        assert row[0] == "REFUNDED"
        assert row[1] == 4
        assert row[2] is not None
        assert str(row[3]) == _user_id(dsn, "demo.admin")


def test_qa_audit_metadata_and_failed_actions_unlogged(client: TestClient, dsn: str) -> None:
    ids = tenant_ids(dsn)
    admin = login(client, "demo.admin")
    doctor = login(client, "demo.doctor")
    tag = f"SYN-QA-AUDIT-{uuid4().hex[:8]}"
    created = create_record(client, admin, ids["patient_id"], tag, doctor_id=ids["doctor_id"])
    rid = created["radiology_id"]
    admin_corr = admin["X-Correlation-ID"]
    doctor_corr = doctor["X-Correlation-ID"]

    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/report",
            json={"report_text": "SYN QA findings", "expected_version": 99},
            headers=doctor,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/report",
            json={"report_text": "SYN QA findings", "expected_version": 1},
            headers=doctor,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/refund",
            json={"expected_version": 1},
            headers=admin,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/refund",
            json={"expected_version": 2},
            headers=admin,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/radiology/records/{rid}/delete",
            json={"expected_version": 3},
            headers=admin,
        ).status_code
        == 200
    )

    with psycopg.connect(dsn) as conn:
        rows = conn.execute(
            "SELECT action, actor_user_id, branch_id, hospital_id, correlation_id, "
            "before_data, after_data FROM ehospital.audit_logs "
            "WHERE entity_id = %s ORDER BY occurred_at, audit_id",
            (rid,),
        ).fetchall()
    assert [r[0] for r in rows] == [
        "radiology:record_create",
        "radiology:record_report",
        "radiology:record_refund",
        "radiology:record_soft_delete",
    ]
    assert str(rows[0][1]) == _user_id(dsn, "demo.admin")
    assert str(rows[1][1]) == _user_id(dsn, "demo.doctor")
    assert str(rows[0][2]) == ids["branch_id"]
    assert str(rows[0][3]) == ids["hospital_id"]
    assert [str(r[4]) for r in rows] == [admin_corr, doctor_corr, admin_corr, admin_corr]
    assert rows[1][5]["status"] == "PENDING"
    assert rows[1][6]["status"] == "REPORTED"
    assert rows[2][5]["status"] == "REPORTED"
    assert rows[2][6]["status"] == "REFUNDED"
    assert rows[3][6]["deleted"] is True


def test_qa_migration_0032_schema_contract(dsn: str) -> None:
    with psycopg.connect(dsn) as conn:
        cols = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'radiology_records'"
            ).fetchall()
        }
        assert {
            "radiology_id",
            "hospital_id",
            "branch_id",
            "patient_id",
            "doctor_id",
            "test_type",
            "test_name",
            "report_text",
            "status",
            "invoice_id",
            "version",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "deleted_at",
            "deleted_by",
        } <= set(cols)
        assert cols["version"] == "integer"
        constraints = {
            r[0]
            for r in conn.execute(
                "SELECT conname FROM pg_constraint "
                "WHERE conrelid = 'ehospital.radiology_records'::regclass"
            ).fetchall()
        }
        assert any("test_type" in c for c in constraints)
        assert any("status" in c for c in constraints)
        perms = {
            r[0]
            for r in conn.execute(
                "SELECT code FROM ehospital.permissions WHERE code LIKE 'radiology:%'"
            ).fetchall()
        }
        assert perms >= {
            "radiology:read",
            "radiology:manage",
            "radiology:report",
            "radiology:refund",
        }
        admin_perms = {
            r[0]
            for r in conn.execute(
                "SELECT p.code FROM ehospital.role_permissions rp "
                "JOIN ehospital.roles r ON r.role_id = rp.role_id "
                "JOIN ehospital.permissions p ON p.permission_id = rp.permission_id "
                "WHERE r.code = 'demo_admin' AND p.code LIKE 'radiology:%'"
            ).fetchall()
        }
        assert admin_perms == perms
        doctor_perms = {
            r[0]
            for r in conn.execute(
                "SELECT p.code FROM ehospital.role_permissions rp "
                "JOIN ehospital.roles r ON r.role_id = rp.role_id "
                "JOIN ehospital.permissions p ON p.permission_id = rp.permission_id "
                "WHERE r.code = 'demo_doctor' AND p.code LIKE 'radiology:%'"
            ).fetchall()
        }
        assert doctor_perms == {"radiology:read", "radiology:report"}


def test_qa_openapi_radiology_contract(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    expected = {
        ("/api/v1/radiology/records", "get"),
        ("/api/v1/radiology/records", "post"),
        ("/api/v1/radiology/records/{radiology_id}", "get"),
        ("/api/v1/radiology/records/{radiology_id}/report", "post"),
        ("/api/v1/radiology/records/{radiology_id}/refund", "post"),
        ("/api/v1/radiology/records/{radiology_id}/delete", "post"),
    }
    actual = {
        (path, method)
        for path, methods in paths.items()
        if path.startswith("/api/v1/radiology")
        for method in methods
        if method in {"get", "post", "put", "patch", "delete"}
    }
    assert actual == expected
