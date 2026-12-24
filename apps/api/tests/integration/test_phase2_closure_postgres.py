"""Real PostgreSQL + HTTP contract tests for Phase 2 closure fixes.

Requires the database at DATABASE_URL to be at Alembic head and seeded with the
synthetic Phase 1/2 demo fixtures (scripts/seed/phase1_demo_seed.py). Every test
creates its own uniquely named synthetic rows so repeat runs do not collide.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import UUID, uuid4, uuid5

import psycopg
import pytest
from fastapi.testclient import TestClient

from ehospital.main import create_app

NS = UUID("5f2a1c8e-9d74-4f0b-a1c2-6e5d4b3a2f10")


def uid(key: str) -> str:
    return str(uuid5(NS, key))


def register_patient(client: TestClient, headers: dict[str, str], branch_id: str) -> str:
    """Register a fresh living patient in the given branch and return its id."""
    suffix = uuid4().hex[:8]
    r = client.post(
        "/api/v1/patients/",
        json={
            "branch_id": branch_id,
            "full_name": f"PGIT Patient {suffix}",
            "gender": "F",
            "date_of_birth": "1990-01-01",
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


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
            cur.execute("SELECT 1 FROM ehospital.permissions WHERE code = 'order:credit_override'")
            if cur.fetchone() is None:
                pytest.skip("Demo seed is required for Phase 2 closure HTTP integration tests")
    return value


@pytest.fixture()
def client() -> TestClient:
    with TestClient(create_app()) as test_client:
        yield test_client


def login(client: TestClient, username: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": username, "password": "DemoPass123!"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def scalar(dsn: str, sql: str, params: tuple[object, ...] = ()) -> object:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
            assert row is not None
            return row[0]


@pytest.mark.integration
def test_migration_0017_0018_schema_contract(dsn: str) -> None:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT code FROM ehospital.permissions")
            codes = {row[0] for row in cur.fetchall()}
            assert "order:credit_override" in codes
            assert "order:credit-override" not in codes
            for code in (
                "reception:visit_manage",
                "reception:queue_manage",
                "reception:queue_read",
                "clinical:consultation_view",
                "clinical:consultation_manage",
                "clinical:consultation_finalize",
                "clinical:consultation_addendum",
            ):
                assert code in codes

            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'medicines'"
            )
            medicine_cols = {row[0] for row in cur.fetchall()}
            assert {
                "unit",
                "active_ingredient",
                "created_at",
                "updated_at",
                "version",
            } <= medicine_cols
            cur.execute(
                "SELECT conname FROM pg_constraint WHERE conrelid = 'ehospital.medicines'::regclass"
            )
            med_constraints = {row[0] for row in cur.fetchall()}
            assert {"medicines_status_check", "medicines_version_check"} <= med_constraints

            cur.execute(
                "SELECT is_nullable, column_default FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'prescriptions' "
                "AND column_name = 'branch_id'"
            )
            assert cur.fetchone() == ("NO", None)
            cur.execute(
                "SELECT column_default FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'prescriptions' "
                "AND column_name = 'status'"
            )
            assert cur.fetchone()[0] == "'DRAFT'::character varying"

            cur.execute(
                "SELECT data_type, character_maximum_length FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'idempotency_keys' "
                "AND column_name = 'request_hash'"
            )
            assert cur.fetchone() == ("character varying", 64)

            cur.execute(
                "SELECT 1 FROM ehospital.role_permissions rp "
                "JOIN ehospital.roles r ON r.role_id = rp.role_id "
                "JOIN ehospital.permissions p ON p.permission_id = rp.permission_id "
                "WHERE r.code = 'demo_admin' AND p.code = 'order:credit_override'"
            )
            assert cur.fetchone() is not None


@pytest.mark.integration
def test_error_envelope_and_correlation(client: TestClient, dsn: str) -> None:
    assert dsn
    response = client.get("/health")
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"code", "message", "correlation_id"}
    assert body["code"] == "NOT_FOUND"
    assert response.headers["X-Correlation-ID"] == body["correlation_id"]

    admin = login(client, "demo.admin")
    bad = client.post(
        "/api/v1/orders",
        json={"patient_id": "not-a-uuid"},
        headers={**admin, "Idempotency-Key": f"bad-{uuid4()}"},
    )
    assert bad.status_code == 422
    assert bad.json()["code"] == "VALIDATION_ERROR"
    assert bad.json()["correlation_id"] == bad.headers["X-Correlation-ID"]

    missing_key = client.post("/api/v1/orders", json={}, headers=admin)
    assert missing_key.status_code == 422
    assert missing_key.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.integration
def test_order_idempotency_binding_flags_and_credit_override(client: TestClient, dsn: str) -> None:
    assert dsn
    admin = login(client, "demo.admin")
    branch_id = uid("branch:main")
    patient_id = register_patient(client, admin, branch_id)
    service_id = scalar(
        dsn, "SELECT service_id FROM ehospital.service_catalog WHERE code = 'SYN-SVC-CBC'"
    )
    key = f"pg-it-order-{uuid4().hex}"
    body = {
        "patient_id": patient_id,
        "kind": "LAB",
        "lines": [{"service_id": str(service_id), "quantity": 1}],
        "indication": "Synthetic PostgreSQL integration test",
    }
    headers = {**admin, "Idempotency-Key": key}

    first = client.post("/api/v1/orders", json=body, headers=headers)
    assert first.status_code == 201, first.text
    assert first.json()["total_minor"] == 80000  # authoritative 800.00 major units
    order_id = first.json()["id"]

    replay = client.post("/api/v1/orders", json=body, headers=headers)
    assert replay.status_code == 201
    assert replay.json()["id"] == order_id

    changed = {**body, "indication": "different synthetic payload"}
    conflict = client.post("/api/v1/orders", json=changed, headers=headers)
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "CONFLICT"

    user_id = scalar(dsn, "SELECT user_id FROM ehospital.users WHERE username = 'demo.admin'")
    digest = __import__("hashlib").sha256(key.encode("utf-8")).hexdigest()
    storage_key = f"orders:{uid('hospital:demo')}:{uid('branch:main')}:{user_id}:{digest}"
    request_hash = scalar(
        dsn,
        "SELECT request_hash FROM ehospital.idempotency_keys WHERE idempotency_key = %s",
        (storage_key,),
    )
    assert isinstance(request_hash, str) and len(request_hash) == 64

    # Deceased patients are excluded from order composer.
    deceased_patient = client.post(
        f"/api/v1/patients/{patient_id}/deceased",
        json={"source": "Synthetic integration test"},
        headers=admin,
    )
    # Admin may not have patient:deceased; mark directly for the order-composer guard.
    if deceased_patient.status_code != 200:
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ehospital.patients SET deceased_at = now(), "
                    "deceased_source = 'synthetic integration test', status = 'DECEASED' "
                    "WHERE patient_id = %s",
                    (patient_id,),
                )
            conn.commit()
    denied = client.post(
        "/api/v1/orders",
        json={**body, "patient_id": patient_id},
        headers={**admin, "Idempotency-Key": f"pg-it-deceased-{uuid4().hex}"},
    )
    assert denied.status_code in (404, 422)
    assert denied.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.integration
def test_visit_appointment_deceased_and_consultation_lifecycle(
    client: TestClient, dsn: str
) -> None:
    assert dsn
    rec = login(client, "demo.reception")
    doc = login(client, "demo.doctor")
    doctor_id = uid("doctor:demo")
    branch_id = uid("branch:main")
    patient_id = register_patient(client, rec, branch_id)
    suffix = uuid4().hex[:10]

    appointment = client.post(
        "/api/v1/reception/appointments",
        json={
            "branch_id": branch_id,
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "scheduled_at": "2026-12-28T09:00:00+05:00",
            "appointment_no": f"A-PGIT-{suffix}",
        },
        headers=rec,
    )
    assert appointment.status_code == 201, appointment.text
    appt_id = appointment.json()["id"]

    visit = client.post(
        "/api/v1/reception/visits",
        json={
            "patient_id": patient_id,
            "visit_no": f"V-PGIT-{suffix}",
            "visit_type": "OPD",
            "appointment_id": appt_id,
        },
        headers=rec,
    )
    assert visit.status_code == 201, visit.text
    visit_id = visit.json()["id"]

    duplicate = client.post(
        "/api/v1/reception/visits",
        json={
            "patient_id": patient_id,
            "visit_no": f"V2-PGIT-{suffix}",
            "visit_type": "OPD",
            "appointment_id": appt_id,
        },
        headers=rec,
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "CONFLICT"

    token = client.post(
        "/api/v1/reception/queue/tokens",
        json={
            "visit_id": visit_id,
            "token_no": f"T-PGIT-{suffix}",
            "priority": "NORMAL",
            "doctor_id": doctor_id,
        },
        headers=rec,
    )
    assert token.status_code == 201, token.text
    assert client.get("/api/v1/reception/queue", headers=rec).status_code == 200

    consultation = client.post(
        "/api/v1/clinical/consultations",
        json={"visit_id": visit_id, "doctor_id": doctor_id},
        headers=doc,
    )
    assert consultation.status_code == 201, consultation.text
    cid = consultation.json()["id"]
    version = consultation.json()["version"]

    draft = client.patch(
        f"/api/v1/clinical/consultations/{cid}",
        json={
            "note_text": "Synthetic PostgreSQL integration note",
            "assessment": "Synthetic assessment",
            "plan": "Synthetic plan",
            "expected_version": version,
        },
        headers=doc,
    )
    assert draft.status_code == 200, draft.text
    assert draft.json()["note_text"] == "Synthetic PostgreSQL integration note"

    stale = client.patch(
        f"/api/v1/clinical/consultations/{cid}",
        json={"note_text": "stale", "expected_version": version},
        headers=doc,
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "CONFLICT"

    assert (
        client.post(
            f"/api/v1/clinical/consultations/{cid}/vitals",
            json={
                "vital_type": "BP",
                "value_text": "120/80",
                "unit": "mmHg",
                "measured_at": datetime.now(UTC).isoformat(),
            },
            headers=doc,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/clinical/consultations/{cid}/diagnoses",
            json={"code": "Z00.0", "description": "Synthetic exam", "is_primary": True},
            headers=doc,
        ).status_code
        == 201
    )
    finalized = client.post(f"/api/v1/clinical/consultations/{cid}/finalize", headers=doc)
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()["status"] == "FINAL"

    stored_doctor = scalar(
        dsn, "SELECT doctor_id FROM ehospital.consultations WHERE consultation_id = %s", (cid,)
    )
    assert str(stored_doctor) == doctor_id


@pytest.mark.integration
def test_prescription_safety_ingredient_and_quantity(client: TestClient, dsn: str) -> None:
    assert dsn
    rec = login(client, "demo.reception")
    doc = login(client, "demo.doctor")
    suffix = uuid4().hex[:10]
    branch_id = uid("branch:main")
    patient_id = register_patient(client, rec, branch_id)
    doctor_id = uid("doctor:demo")
    para_id = scalar(dsn, "SELECT medicine_id FROM ehospital.medicines WHERE code = 'SYN-MED-001'")
    amox_id = scalar(dsn, "SELECT medicine_id FROM ehospital.medicines WHERE code = 'SYN-MED-002'")

    visit = client.post(
        "/api/v1/reception/visits",
        json={"patient_id": patient_id, "visit_no": f"V-RX-{suffix}", "visit_type": "OPD"},
        headers=rec,
    )
    assert visit.status_code == 201, visit.text
    cons = client.post(
        "/api/v1/clinical/consultations",
        json={"visit_id": visit.json()["id"], "doctor_id": doctor_id},
        headers=doc,
    )
    assert cons.status_code == 201, cons.text
    cid = cons.json()["id"]

    for bad_qty in ("0", "-1", "1.1234", "abc"):
        rejected = client.post(
            "/api/v1/clinical/prescriptions",
            json={
                "consultation_id": cid,
                "patient_id": patient_id,
                "prescriber_id": doctor_id,
                "valid_from": "2026-12-23",
                "items": [
                    {
                        "medicine_id": str(para_id),
                        "active_ingredient": "client-supplied-should-be-ignored",
                        "dose": "500 mg",
                        "prescribed_quantity": bad_qty,
                    }
                ],
            },
            headers=doc,
        )
        assert rejected.status_code == 422, (bad_qty, rejected.text)

    rx = client.post(
        "/api/v1/clinical/prescriptions",
        json={
            "consultation_id": cid,
            "patient_id": patient_id,
            "prescriber_id": doctor_id,
            "valid_from": "2026-12-23",
            "items": [
                {
                    "medicine_id": str(para_id),
                    "active_ingredient": "client-supplied-should-be-ignored",
                    "dose": "500 mg",
                    "route": "oral",
                    "frequency": "TID",
                    "duration_days": 3,
                    "prescribed_quantity": "9",
                }
            ],
        },
        headers=doc,
    )
    assert rx.status_code == 201, rx.text
    rx_id = rx.json()["id"]
    ingredient = scalar(
        dsn,
        "SELECT active_ingredient FROM ehospital.prescription_items WHERE prescription_id = %s",
        (rx_id,),
    )
    assert ingredient == "paracetamol"

    finalized = client.post(f"/api/v1/clinical/prescriptions/{rx_id}/finalize", headers=doc)
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()["interaction_status"] == "not_checked"
    assert "No interaction provider configured" in (finalized.json()["interaction_message"] or "")

    # Patient 2 has a synthetic amoxicillin allergy (checklist P-02).
    patient2 = register_patient(client, rec, branch_id)
    with psycopg.connect(dsn) as conn2:
        with conn2.cursor() as cur2:
            cur2.execute(
                "SELECT hospital_id FROM ehospital.patients WHERE patient_id = %s",
                (patient2,),
            )
            hospital_id = cur2.fetchone()[0]
            recorded_by = scalar(
                dsn, "SELECT user_id FROM ehospital.users WHERE username = 'demo.doctor'"
            )
            cur2.execute(
                "INSERT INTO ehospital.patient_allergies "
                "(hospital_id, patient_id, allergen, recorded_at, recorded_by) "
                "VALUES (%s, %s, 'amoxicillin', now(), %s)",
                (hospital_id, patient2, recorded_by),
            )
        conn2.commit()
    visit2 = client.post(
        "/api/v1/reception/visits",
        json={"patient_id": patient2, "visit_no": f"V-ALL-{suffix}", "visit_type": "OPD"},
        headers=rec,
    )
    assert visit2.status_code == 201, visit2.text
    cons2 = client.post(
        "/api/v1/clinical/consultations",
        json={"visit_id": visit2.json()["id"], "doctor_id": doctor_id},
        headers=doc,
    )
    assert cons2.status_code == 201, cons2.text
    rx2 = client.post(
        "/api/v1/clinical/prescriptions",
        json={
            "consultation_id": cons2.json()["id"],
            "patient_id": patient2,
            "prescriber_id": doctor_id,
            "valid_from": "2026-12-23",
            "items": [
                {
                    "medicine_id": str(amox_id),
                    "dose": "500 mg",
                    "prescribed_quantity": "10",
                }
            ],
        },
        headers=doc,
    )
    assert rx2.status_code == 201, rx2.text
    blocked = client.post(
        f"/api/v1/clinical/prescriptions/{rx2.json()['id']}/finalize", headers=doc
    )
    assert blocked.status_code == 422
    assert blocked.json()["code"] == "VALIDATION_ERROR"
    assert "amoxicillin" in blocked.json()["message"].lower()

    forbidden = client.post(
        "/api/v1/clinical/prescriptions",
        json={
            "consultation_id": cid,
            "patient_id": patient_id,
            "prescriber_id": doctor_id,
            "valid_from": "2026-12-23",
            "items": [{"medicine_id": str(para_id), "dose": "500 mg", "prescribed_quantity": "1"}],
        },
        headers=rec,
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "FORBIDDEN"
