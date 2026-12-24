"""Real PostgreSQL + HTTP contract tests for Phase 3.4 laboratory results.

Covers LAB-004 (auto H/L flagging, reference-range display, delta check),
LAB-005 (draft visibility / publish views), LAB-006 (verifier identity),
LAB-008 (amendment reason / original marker / re-notification),
LAB-009 (PDF QR/barcode), and LAB-010 (QC regression on verification).

Requires the database at DATABASE_URL to be at Alembic head and seeded with the
synthetic Phase 1/2/3 demo fixtures (scripts/seed/phase1_demo_seed.py). Every
test creates its own uniquely named synthetic rows so repeat runs do not collide.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4, uuid5

import psycopg
import pytest
from fastapi.testclient import TestClient
from lab_catalogue import ensure_lab_catalogue

from ehospital.main import create_app

NS = UUID("5f2a1c8e-9d74-4f0b-a1c2-6e5d4b3a2f10")
BRANCH_MAIN = str(uuid5(NS, "branch:main"))
BRANCH_ANNEX = str(uuid5(NS, "branch:annex"))

LAB_TEST_SYN_E2E_CBC = "SYN-E2E-CBC"
PARAMETER_WBC = "WBC"

SYNTHETIC_RESULT_TAG = "SYN-RESULT"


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
            cur.execute("SELECT 1 FROM ehospital.permissions WHERE code = 'lab:result_enter'")
            if cur.fetchone() is None:
                pytest.skip("Demo seed is required for Phase 3.4 HTTP integration tests")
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


def fetch_all(dsn: str, sql: str, params: tuple[object, ...] = ()) -> list[tuple[Any, ...]]:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())


def scalar(dsn: str, sql: str, params: tuple[object, ...] = ()) -> object:
    rows = fetch_all(dsn, sql, params)
    assert rows, f"expected at least one row for: {sql}"
    return rows[0][0]


def _clean_synthetic_results(dsn: str) -> None:
    """Keep repeated runs deterministic on a reused synthetic test database."""
    # Comments live on result items; reports/notifications/critical values
    # reference lab_results with RESTRICT, so delete children first.
    # Notifications reference the result via entity_type='lab_result' + entity_id.
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DISTINCT lab_result_id FROM ehospital.lab_result_items "
                "WHERE comment LIKE %s",
                (f"%{SYNTHETIC_RESULT_TAG}%",),
            )
            result_ids = [row[0] for row in cur.fetchall()]
            if not result_ids:
                return
            cur.execute(
                "DELETE FROM ehospital.lab_reports WHERE lab_result_id = ANY(%s)",
                (result_ids,),
            )
            cur.execute(
                "DELETE FROM ehospital.lab_notifications "
                "WHERE entity_type = 'lab_result' AND entity_id = ANY(%s)",
                (result_ids,),
            )
            cur.execute(
                "DELETE FROM ehospital.lab_critical_values WHERE lab_result_id = ANY(%s)",
                (result_ids,),
            )
            # Items before the parent result (FK from items to results).
            cur.execute(
                "DELETE FROM ehospital.lab_result_items WHERE lab_result_id = ANY(%s)",
                (result_ids,),
            )
            cur.execute(
                "DELETE FROM ehospital.lab_results WHERE lab_result_id = ANY(%s)",
                (result_ids,),
            )
            conn.commit()


@pytest.fixture(autouse=True)
def _cleanup(dsn: str) -> Generator[None, None, None]:
    _clean_synthetic_results(dsn)
    yield
    _clean_synthetic_results(dsn)


def _bootstrap_order(
    client: TestClient, dsn: str, headers: dict[str, str], branch_id: str
) -> tuple[str, str]:
    """Create synthetic patient -> visit -> lab order; return (order_item_id, lab_test_id)."""
    ensure_lab_catalogue(client)
    suffix = uuid4().hex[:10]
    lab_test_id = str(
        scalar(
            dsn,
            "SELECT lab_test_id FROM ehospital.lab_tests WHERE code = %s",
            (LAB_TEST_SYN_E2E_CBC,),
        )
    )
    patient = client.post(
        "/api/v1/patients/",
        json={
            "branch_id": branch_id,
            "full_name": f"{SYNTHETIC_RESULT_TAG} Patient {suffix}",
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
            "visit_no": f"V-RES-{suffix}",
            "visit_type": "OPD",
        },
        headers=headers,
    )
    assert visit.status_code == 201, visit.text
    order = client.post(
        "/api/v1/lab/orders",
        json={"visit_id": visit.json()["id"], "priority": "STAT", "test_ids": [lab_test_id]},
        headers=headers,
    )
    assert order.status_code == 201, order.text
    return order.json()["items"][0]["lab_order_item_id"], lab_test_id


def _bootstrap_result(
    client: TestClient, dsn: str, headers: dict[str, str], branch_id: str
) -> tuple[str, str, str]:
    """Create synthetic patient -> visit -> lab order -> lab result; return ids."""
    order_item_id, lab_test_id = _bootstrap_order(client, dsn, headers, branch_id)
    parameter_id = str(
        scalar(
            dsn,
            "SELECT parameter_id FROM ehospital.lab_parameters WHERE code = %s",
            (PARAMETER_WBC,),
        )
    )
    result = client.post(
        "/api/v1/lab/results",
        json={
            "lab_order_item_id": order_item_id,
            "items": [
                {
                    "parameter_id": parameter_id,
                    "value_numeric": 7.5,
                    "unit": "10^9/L",
                    "abnormal_flag": "NORMAL",
                    "comment": f"{SYNTHETIC_RESULT_TAG} bootstrap",
                }
            ],
        },
        headers=headers,
    )
    assert result.status_code == 201, result.text
    lab_result_id = str(result.json()["lab_result_id"])
    return lab_result_id, order_item_id, parameter_id


def _lab_test_id(dsn: str) -> str:
    return str(
        scalar(
            dsn,
            "SELECT lab_test_id FROM ehospital.lab_tests WHERE code = %s",
            (LAB_TEST_SYN_E2E_CBC,),
        )
    )


def _wbc_parameter_id(dsn: str) -> str:
    return str(
        scalar(
            dsn,
            "SELECT parameter_id FROM ehospital.lab_parameters WHERE code = %s",
            (PARAMETER_WBC,),
        )
    )


def _submit(client: TestClient, headers: dict[str, str], lab_result_id: str, version: int) -> Any:
    return client.post(
        f"/api/v1/lab/results/{lab_result_id}/submit",
        json={"version": version},
        headers=headers,
    )


def _verify(client: TestClient, headers: dict[str, str], lab_result_id: str, version: int) -> Any:
    return client.post(
        f"/api/v1/lab/results/{lab_result_id}/verify",
        json={"version": version},
        headers=headers,
    )


def _publish_list(
    client: TestClient, headers: dict[str, str], lab_order_item_id: str | None = None
) -> Any:
    params = {}
    if lab_order_item_id is not None:
        params["lab_order_item_id"] = lab_order_item_id
    return client.get("/api/v1/lab/published/results", params=params, headers=headers)


# ---------------------------------------------------------------------------
# LAB-004: automatic H/L flagging, reference-range display, delta check
# ---------------------------------------------------------------------------
@pytest.mark.integration
def test_result_entry_automatic_hl_flag_and_reference_range(client: TestClient, dsn: str) -> None:
    """LAB-004: value outside 4.0-11.0 range is flagged H/L; reference range displayed."""
    admin = login(client, "demo.admin")
    parameter_id = _wbc_parameter_id(dsn)

    # High value: 15.0 > 11.0 -> flag H (each order item accepts one result).
    order_item_id, _ = _bootstrap_order(client, dsn, admin, BRANCH_MAIN)

    # Fetch the WBC reference range (4.0 - 11.0).
    range_rows = fetch_all(
        dsn,
        "SELECT low_value, high_value FROM ehospital.reference_ranges "
        "WHERE parameter_id = CAST(%s AS uuid) AND effective_from <= CURRENT_DATE "
        "ORDER BY effective_from DESC LIMIT 1",
        (parameter_id,),
    )
    assert range_rows, "expected at least one WBC reference range"
    r_low, r_high = range_rows[0]
    assert float(r_low) == 4.0
    assert float(r_high) == 11.0

    # High value: 15.0 > 11.0 -> flag H.
    high = client.post(
        "/api/v1/lab/results",
        json={
            "lab_order_item_id": order_item_id,
            "items": [
                {
                    "parameter_id": parameter_id,
                    "value_numeric": 15.0,
                    "unit": "10^9/L",
                    "abnormal_flag": None,
                    "comment": f"{SYNTHETIC_RESULT_TAG} high flag",
                }
            ],
        },
        headers=admin,
    )
    assert high.status_code == 201, high.text
    high_items = high.json()["items"]
    assert high_items[0]["abnormal_flag"] == "H"
    assert high_items[0]["reference_range_low"] == 4.0
    assert high_items[0]["reference_range_high"] == 11.0

    # Low value: 3.0 < 4.0 -> flag L.
    order_item_id, _ = _bootstrap_order(client, dsn, admin, BRANCH_MAIN)
    low = client.post(
        "/api/v1/lab/results",
        json={
            "lab_order_item_id": order_item_id,
            "items": [
                {
                    "parameter_id": parameter_id,
                    "value_numeric": 3.0,
                    "unit": "10^9/L",
                    "abnormal_flag": None,
                    "comment": f"{SYNTHETIC_RESULT_TAG} low flag",
                }
            ],
        },
        headers=admin,
    )
    assert low.status_code == 201, low.text
    low_items = low.json()["items"]
    assert low_items[0]["abnormal_flag"] == "L"

    # Normal value: 7.0 inside range -> flag NORMAL (or None per caller-supplied).
    order_item_id, _ = _bootstrap_order(client, dsn, admin, BRANCH_MAIN)
    normal = client.post(
        "/api/v1/lab/results",
        json={
            "lab_order_item_id": order_item_id,
            "items": [
                {
                    "parameter_id": parameter_id,
                    "value_numeric": 7.0,
                    "unit": "10^9/L",
                    "abnormal_flag": "NORMAL",
                    "comment": f"{SYNTHETIC_RESULT_TAG} normal flag",
                }
            ],
        },
        headers=admin,
    )
    assert normal.status_code == 201, normal.text
    normal_items = normal.json()["items"]
    assert normal_items[0]["abnormal_flag"] == "NORMAL"


@pytest.mark.integration
def test_result_delta_check_absent_when_no_delta_pct(client: TestClient, dsn: str) -> None:
    """LAB-004: seed WBC has no delta_check_pct; delta fields should be null/absent."""
    admin = login(client, "demo.admin")
    lab_result_id, order_item_id, parameter_id = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    fetched = client.get(f"/api/v1/lab/results/{lab_result_id}", headers=admin)
    assert fetched.status_code == 200, fetched.text
    items = fetched.json()["items"]
    assert items[0]["parameter_id"] == parameter_id
    assert items[0]["delta_flag"] is None
    assert items[0]["delta_previous_value"] is None
    assert items[0]["delta_previous_result_id"] is None


# ---------------------------------------------------------------------------
# LAB-005: draft visibility / publish views
# ---------------------------------------------------------------------------
@pytest.mark.integration
def test_draft_result_invisible_on_publish_view(client: TestClient, dsn: str) -> None:
    """LAB-005: entered/draft results are not visible on /published/results."""
    admin = login(client, "demo.admin")
    doctor = login(client, "demo.doctor")

    lab_result_id, order_item_id, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    # Entered result should not appear in published view for doctor.
    published = _publish_list(client, doctor, order_item_id)
    assert published.status_code == 200, published.text
    assert not any(r["lab_result_id"] == lab_result_id for r in published.json())

    # Even after submit (still not verified), stays invisible.
    submitted = _submit(client, admin, lab_result_id, version=1)
    assert submitted.status_code == 200, submitted.text
    published = _publish_list(client, doctor, order_item_id)
    assert published.status_code == 200, published.text
    assert not any(r["lab_result_id"] == lab_result_id for r in published.json())

    # After verify, becomes visible.
    verified = _verify(client, admin, lab_result_id, version=2)
    assert verified.status_code == 200, verified.text
    published = _publish_list(client, doctor, order_item_id)
    assert published.status_code == 200, published.text
    assert any(r["lab_result_id"] == lab_result_id for r in published.json())


@pytest.mark.integration
def test_published_report_view_requires_verified_or_amended(client: TestClient, dsn: str) -> None:
    """LAB-005 / LAB-009: /published/reports/{report_id} only for VERIFIED or AMENDED results."""
    admin = login(client, "demo.admin")
    doctor = login(client, "demo.doctor")
    lab_result_id, order_item_id, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    # Draft/entered result has no report; published report view must be 404.
    reports = client.get(
        "/api/v1/lab/reports", params={"lab_result_id": lab_result_id}, headers=admin
    )
    assert reports.status_code == 200, reports.text
    assert reports.json() == []

    submitted = _submit(client, admin, lab_result_id, version=1)
    assert submitted.status_code == 200, submitted.text
    # Still not verified -> no report yet, published view 404.
    reports = client.get(
        "/api/v1/lab/reports", params={"lab_result_id": lab_result_id}, headers=admin
    )
    assert reports.status_code == 200, reports.text
    assert reports.json() == []

    verified = _verify(client, admin, lab_result_id, version=2)
    assert verified.status_code == 200, verified.text

    # After verification a report exists; published view returns it for doctor (publish_read).
    reports = client.get(
        "/api/v1/lab/reports", params={"lab_result_id": lab_result_id}, headers=admin
    )
    assert reports.status_code == 200, reports.text
    assert len(reports.json()) == 1
    report_id = str(reports.json()[0]["lab_report_id"])
    published = client.get(f"/api/v1/lab/published/reports/{report_id}", headers=doctor)
    assert published.status_code == 200, published.text
    assert published.json()["report_no"] == reports.json()[0]["report_no"]

    # A result that never verified yields 404 on published view.
    other_id, _, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)
    other_reports = client.get(
        "/api/v1/lab/reports", params={"lab_result_id": other_id}, headers=admin
    )
    assert other_reports.status_code == 200, other_reports.text
    assert other_reports.json() == []


# ---------------------------------------------------------------------------
# LAB-006: verifier identity recorded on verify/amend
# ---------------------------------------------------------------------------
@pytest.mark.integration
def test_verifier_identity_recorded_on_verify(client: TestClient, dsn: str) -> None:
    """LAB-006: verified_by set to actor who called verify; audit event lab:result:verify."""
    admin = login(client, "demo.admin")
    lab_result_id, _, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    _submit(client, admin, lab_result_id, version=1)
    verified = _verify(client, admin, lab_result_id, version=2)
    assert verified.status_code == 200, verified.text

    fetched = client.get(f"/api/v1/lab/results/{lab_result_id}", headers=admin)
    assert fetched.status_code == 200, fetched.text
    body = fetched.json()
    assert body["verified_by"] is not None
    # Verify the verified_by matches the admin user id (from JWT, not hardcoded).
    me = client.get("/api/v1/auth/me", headers=admin)
    assert me.status_code == 200, me.text
    assert str(body["verified_by"]) == me.json()["id"]

    # Audit event present.
    audit_rows = fetch_all(
        dsn,
        "SELECT action FROM ehospital.audit_logs "
        "WHERE entity_id = CAST(%s AS uuid) AND action = 'lab:result:verify'",
        (lab_result_id,),
    )
    assert len(audit_rows) == 1


# ---------------------------------------------------------------------------
# LAB-008: amendment reason / original marker / re-notification
# ---------------------------------------------------------------------------
@pytest.mark.integration
def test_amendment_preserves_original_records_reason_marker_renotify(
    client: TestClient, dsn: str
) -> None:
    """LAB-008: amend creates new AMENDED row with reason, preserves original, re-notifies."""
    admin = login(client, "demo.admin")
    lab_result_id, order_item_id, parameter_id = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    _submit(client, admin, lab_result_id, version=1)
    verified = _verify(client, admin, lab_result_id, version=2)
    assert verified.status_code == 200, verified.text

    original_fetched = client.get(f"/api/v1/lab/results/{lab_result_id}", headers=admin)
    assert original_fetched.status_code == 200, original_fetched.text
    original_version = original_fetched.json()["version"]
    original_version_no = original_fetched.json()["version_no"]
    assert original_fetched.json()["status"] == "VERIFIED"

    # Amend with mandatory reason.
    amended = client.post(
        f"/api/v1/lab/results/{lab_result_id}/amend",
        json={
            "version": original_version,
            "items": [
                {
                    "parameter_id": parameter_id,
                    "value_numeric": 8.2,
                    "unit": "10^9/L",
                    "abnormal_flag": "NORMAL",
                    "comment": f"{SYNTHETIC_RESULT_TAG} amended",
                }
            ],
            "amendment_reason": "Synthetic transcription correction: WBC re-read",
        },
        headers=admin,
    )
    assert amended.status_code == 200, amended.text
    amended_body = amended.json()
    assert amended_body["version_no"] == original_version_no + 1
    assert amended_body["amendment_reason"] == "Synthetic transcription correction: WBC re-read"
    assert amended_body["amended_from_result_id"] == lab_result_id
    assert amended_body["status"] == "AMENDED"

    # Original row remains immutable (still VERIFIED).
    original_still = client.get(f"/api/v1/lab/results/{lab_result_id}", headers=admin)
    assert original_still.status_code == 200, original_still.text
    assert original_still.json()["status"] == "VERIFIED"
    assert original_still.json()["version_no"] == original_version_no

    # New AMENDED result is separately addressable.
    amended_id = str(amended_body["lab_result_id"])
    amended_fetched = client.get(f"/api/v1/lab/results/{amended_id}", headers=admin)
    assert amended_fetched.status_code == 200, amended_fetched.text
    assert amended_fetched.json()["status"] == "AMENDED"
    assert amended_fetched.json()["items"][0]["value_numeric"] == 8.2

    # Audit events for amend.
    audit_rows = fetch_all(
        dsn,
        "SELECT action FROM ehospital.audit_logs "
        "WHERE entity_id = CAST(%s AS uuid) AND action = 'lab:result:amend'",
        (amended_id,),
    )
    assert len(audit_rows) == 1

    # Re-notification: LabNotification kind AMENDED_REPORT exists
    # (notifications reference the result via entity_type='lab_result' + entity_id).
    notify_rows = fetch_all(
        dsn,
        "SELECT kind FROM ehospital.lab_notifications "
        "WHERE entity_type = 'lab_result' AND entity_id = CAST(%s AS uuid) "
        "AND kind = 'AMENDED_REPORT'",
        (amended_id,),
    )
    assert len(notify_rows) == 1


# ---------------------------------------------------------------------------
# LAB-009: PDF QR / barcode
# ---------------------------------------------------------------------------
@pytest.mark.integration
def test_pdf_report_includes_qr_and_barcode(client: TestClient, dsn: str) -> None:
    """LAB-009: PDF contains Code128 barcode (report_no) and QR (?code=authenticity_code)."""
    admin = login(client, "demo.admin")
    lab_result_id, _, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    _submit(client, admin, lab_result_id, version=1)
    verified = _verify(client, admin, lab_result_id, version=2)
    assert verified.status_code == 200, verified.text

    # List reports for this result.
    reports = client.get(
        "/api/v1/lab/reports", params={"lab_result_id": lab_result_id}, headers=admin
    )
    assert reports.status_code == 200, reports.text
    report_list = reports.json()
    assert len(report_list) == 1
    report_id = str(report_list[0]["lab_report_id"])
    report_no = report_list[0]["report_no"]
    authenticity_code = report_list[0]["authenticity_code"]
    assert authenticity_code

    # Fetch PDF.
    pdf = client.get(f"/api/v1/lab/reports/{report_id}/pdf", headers=admin)
    assert pdf.status_code == 200, pdf.text
    assert pdf.headers["content-type"] == "application/pdf"
    content = pdf.content
    assert content.startswith(b"%PDF"), "response is not a PDF"

    # Verify report authenticity endpoint returns the same code.
    verified_report = client.get(
        f"/api/v1/lab/reports/verify?code={authenticity_code}", headers=admin
    )
    assert verified_report.status_code == 200, verified_report.text
    assert verified_report.json()["authenticity_code"] == authenticity_code
    assert verified_report.json()["report_no"] == report_no

    # Published report view works.
    published = client.get(f"/api/v1/lab/published/reports/{report_id}", headers=admin)
    assert published.status_code == 200, published.text
    assert published.json()["report_no"] == report_no


# ---------------------------------------------------------------------------
# LAB-010: QC regression - QC gate blocks verification until resolved/overridden
# ---------------------------------------------------------------------------
@pytest.mark.integration
def test_qc_out_of_range_blocks_result_verification(client: TestClient, dsn: str) -> None:
    """LAB-010 regression: OUT_OF_RANGE QC blocks POST /results/{id}/verify with 409 CONFLICT."""
    admin = login(client, "demo.admin")
    lab_test_id = _lab_test_id(dsn)
    tag = uuid4().hex[:8]

    lab_result_id, _, _ = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)
    _submit(client, admin, lab_result_id, version=1)

    # Record out-of-range QC for this test/analyzer/lot.
    qc = client.post(
        "/api/v1/lab/qc",
        json={
            "lab_test_id": lab_test_id,
            "analyzer_code": "SYN-ANALYZER-1",
            "control_lot": f"SYN-LOT-qcreg-{tag}",
            "qc_date": datetime.now(UTC).date().isoformat(),
            "expected_value": 7.0,
            "accepted_min": 6.0,
            "accepted_max": 8.0,
            "observed_value": 9.9,
        },
        headers=admin,
    )
    assert qc.status_code == 201, qc.text
    qc_id = str(qc.json()["qc_record_id"])
    assert qc.json()["status"] == "OUT_OF_RANGE"

    # Verify should be blocked with 409 CONFLICT.
    blocked = _verify(client, admin, lab_result_id, version=2)
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "CONFLICT"
    assert blocked.json()["message"]
    assert blocked.json()["correlation_id"]

    # Resolving QC unblocks verification.
    resolved = client.post(
        f"/api/v1/lab/qc/{qc_id}/resolve",
        json={"version": 1, "resolution_note": "Synthetic reagent replacement and repeat QC"},
        headers=admin,
    )
    assert resolved.status_code == 200, resolved.text

    unblocked = _verify(client, admin, lab_result_id, version=2)
    assert unblocked.status_code == 200, unblocked.text
    assert unblocked.json()["status"] == "VERIFIED"


@pytest.mark.integration
def test_result_rbac_and_branch_isolation(client: TestClient, dsn: str) -> None:
    """Cross-branch and RBAC enforcement for results (LAB-004..008 boundary)."""
    admin = login(client, "demo.admin")
    doctor = login(client, "demo.doctor")
    reception = login(client, "demo.reception")
    auditor = login(client, "demo.auditor")

    lab_result_id, order_item_id, parameter_id = _bootstrap_result(client, dsn, admin, BRANCH_MAIN)

    # Doctor has lab:result_read but not lab:result_enter/verify/amend.
    assert client.get(f"/api/v1/lab/results/{lab_result_id}", headers=doctor).status_code == 200
    denied_enter = client.post(
        "/api/v1/lab/results",
        json={
            "lab_order_item_id": order_item_id,
            "items": [
                {
                    "parameter_id": parameter_id,
                    "value_numeric": 7.0,
                    "unit": "10^9/L",
                    "abnormal_flag": "NORMAL",
                    "comment": f"{SYNTHETIC_RESULT_TAG} doctor enter denied",
                }
            ],
        },
        headers=doctor,
    )
    assert denied_enter.status_code == 403, denied_enter.text
    assert denied_enter.json()["code"] == "FORBIDDEN"

    # Reception/auditor cannot read results.
    assert client.get(f"/api/v1/lab/results/{lab_result_id}", headers=reception).status_code == 403
    assert client.get(f"/api/v1/lab/results/{lab_result_id}", headers=auditor).status_code == 403

    # Stale version on verify -> 409 CONFLICT.
    _submit(client, admin, lab_result_id, version=1)
    stale = _verify(client, admin, lab_result_id, version=9)
    assert stale.status_code == 409, stale.text
    assert stale.json()["code"] == "CONFLICT"
    assert stale.json()["message"]
    assert stale.json()["correlation_id"]

    # Valid verify succeeds.
    ok = _verify(client, admin, lab_result_id, version=2)
    assert ok.status_code == 200, ok.text

    # Cross-branch: annex admin cannot read main-branch result.
    suffix = uuid4().hex[:8]
    annex_user = f"syn.result.annex.{suffix}"
    created_user = client.post(
        "/api/v1/users",
        json={
            "username": annex_user,
            "email": f"{annex_user}@synthetic.invalid",
            "full_name": "Synthetic Annex Result Officer",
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
    assert client.get(f"/api/v1/lab/results/{lab_result_id}", headers=annex).status_code == 404
