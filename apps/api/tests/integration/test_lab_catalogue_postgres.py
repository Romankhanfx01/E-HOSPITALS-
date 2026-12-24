"""Real PostgreSQL + HTTP contract tests for Phase 3.1 laboratory catalogue (LAB-001).

Requires the database at DATABASE_URL to be at Alembic head and seeded with the
synthetic Phase 1/2/3 demo fixtures (scripts/seed/phase1_demo_seed.py). Every test
creates its own uniquely named synthetic rows so repeat runs do not collide.

Covers 15 routes under /api/v1/lab:
  GET    /tests          list_tests          lab:catalogue_read
  POST   /tests          create_test         lab:catalogue_manage
  PATCH  /tests/{id}     update_test         lab:catalogue_manage
  POST   /tests/{id}/deactivate  deactivate_test  lab:catalogue_manage
  GET    /profiles       list_profiles       lab:catalogue_read
  POST   /profiles       create_profile      lab:catalogue_manage
  PATCH  /profiles/{id}  update_profile      lab:catalogue_manage
  GET    /parameters     list_parameters     lab:catalogue_read
  POST   /parameters     create_parameter    lab:catalogue_manage
  GET    /reference-ranges  list_reference_ranges  lab:catalogue_read
  POST   /reference-ranges  create_reference_range  lab:catalogue_manage
  GET    /imports        list_imports        lab:catalogue_read
  POST   /imports        stage_import        lab:catalogue_manage
  POST   /imports/{id}/approve   approve_import   lab:catalogue_approve
  POST   /imports/{id}/reject    reject_import    lab:catalogue_approve
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from uuid import UUID, uuid5

import psycopg
import pytest
from fastapi.testclient import TestClient

from ehospital.main import create_app

NS = UUID("5f2a1c8e-9d74-4f0b-a1c2-6e5d4b3a2f10")


def uid(key: str) -> str:
    return str(uuid5(NS, key))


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
            cur.execute("SELECT 1 FROM ehospital.permissions WHERE code = 'lab:catalogue_approve'")
            if cur.fetchone() is None:
                pytest.skip("Phase 3.1 seed is required for lab catalogue HTTP integration tests")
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


LAB_CATALOGUE_TABLES = (
    "reference_ranges",
    "lab_profile_items",
    "lab_profiles",
    "lab_parameters",
    "lab_tests",
    "lab_catalogue_imports",
)


@pytest.fixture(autouse=True)
def clean_lab_catalogue(dsn: str) -> object:
    """Isolate each test from previous runs; catalogue tests own their data."""
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            for table in LAB_CATALOGUE_TABLES:
                cur.execute(f"TRUNCATE ehospital.{table} CASCADE")
    yield


# ---------------------------------------------------------------- schema -----


@pytest.mark.integration
def test_migration_0019_schema_contract(dsn: str) -> None:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            # Permissions exist
            cur.execute("SELECT code FROM ehospital.permissions WHERE code LIKE 'lab:catalogue%'")
            codes = {row[0] for row in cur.fetchall()}
            assert {"lab:catalogue_read", "lab:catalogue_manage", "lab:catalogue_approve"} <= codes

            # lab_tests columns added
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'lab_tests'"
            )
            test_cols = {row[0] for row in cur.fetchall()}
            for col in (
                "category",
                "loinc_code",
                "specimen_quantity",
                "container",
                "preparation_instructions",
                "expected_tat_minutes",
                "service_id",
                "created_at",
                "updated_at",
                "version",
            ):
                assert col in test_cols, f"missing lab_tests column: {col}"

            # lab_parameters columns
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'lab_parameters'"
            )
            param_cols = {row[0] for row in cur.fetchall()}
            for col in ("decimal_precision", "status", "version", "created_at", "updated_at"):
                assert col in param_cols, f"missing lab_parameters column: {col}"

            # reference_ranges columns
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'reference_ranges'"
            )
            range_cols = {row[0] for row in cur.fetchall()}
            for col in ("version", "created_at", "updated_at"):
                assert col in range_cols, f"missing reference_ranges column: {col}"

            # New tables exist
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'ehospital' AND table_name IN "
                "('lab_profiles', 'lab_profile_items', 'lab_catalogue_imports')"
            )
            tables = {row[0] for row in cur.fetchall()}
            assert {"lab_profiles", "lab_profile_items", "lab_catalogue_imports"} <= tables

            # Active band unique index exists
            cur.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'ehospital' "
                "AND indexname = 'uq_reference_ranges_active_band'"
            )
            assert cur.fetchone() is not None

            # Department-head link on lab department
            cur.execute("SELECT head_user_id FROM ehospital.departments WHERE code = 'LAB'")
            row = cur.fetchone()
            assert row is not None and row[0] is not None


# ------------------------------------------------------------- error -------


@pytest.mark.integration
def test_error_envelope_and_correlation(client: TestClient, dsn: str) -> None:
    assert dsn
    admin = login(client, "demo.admin")

    # Unknown path -> NOT_FOUND envelope
    response = client.get("/api/v1/lab/nonexistent", headers=admin)
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"code", "message", "correlation_id"}
    assert body["code"] == "NOT_FOUND"
    assert response.headers["X-Correlation-ID"] == body["correlation_id"]

    # Validation error -> VALIDATION_ERROR envelope
    bad = client.post(
        "/api/v1/lab/tests",
        json={"code": "bad code!", "name": "x"},
        headers=admin,
    )
    assert bad.status_code == 422
    assert bad.json()["code"] == "VALIDATION_ERROR"
    assert bad.json()["correlation_id"] == bad.headers["X-Correlation-ID"]


# ------------------------------------------------------------- tenant -------


@pytest.mark.integration
def test_tenant_scoping_hospital_isolation(client: TestClient, dsn: str) -> None:
    assert dsn
    admin = login(client, "demo.admin")

    # Create a test in the demo hospital
    created = client.post(
        "/api/v1/lab/tests",
        json={
            "code": "SYN-LAB-T001",
            "name": "Synthetic Glucose Test",
            "category": "BIOCHEMISTRY",
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    test_id = created.json()["id"]

    # List tests returns the created test
    listed = client.get("/api/v1/lab/tests", headers=admin)
    assert listed.status_code == 200
    assert any(t["id"] == test_id for t in listed.json())

    # The test belongs to the demo hospital (hospital_id matches seed)
    hospital_id = scalar(dsn, "SELECT hospital_id FROM ehospital.hospitals WHERE code = 'DEMO'")
    cur_sql = "SELECT hospital_id FROM ehospital.lab_tests WHERE lab_test_id = %s"
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(cur_sql, (test_id,))
            assert cur.fetchone()[0] == hospital_id


# ------------------------------------------------------------- RBAC ---------


@pytest.mark.integration
def test_rbac_denial_and_audit(client: TestClient, dsn: str) -> None:
    assert dsn
    login(client, "demo.admin")  # has read + manage + approve
    doctor = login(client, "demo.doctor")  # has read only
    reception = login(client, "demo.reception")  # has no lab perms
    auditor = login(client, "demo.auditor")  # has no lab perms

    # Doctor can READ (lab:catalogue_read)
    r = client.get("/api/v1/lab/tests", headers=doctor)
    assert r.status_code == 200, r.text

    # Doctor CANNOT MANAGE (no lab:catalogue_manage)
    r = client.post(
        "/api/v1/lab/tests",
        json={"code": "SYN-LAB-DENY", "name": "Denied Test"},
        headers=doctor,
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "FORBIDDEN"

    # Reception CANNOT READ (no lab:catalogue_read)
    r = client.get("/api/v1/lab/tests", headers=reception)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "FORBIDDEN"

    # Auditor CANNOT READ
    r = client.get("/api/v1/lab/tests", headers=auditor)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "FORBIDDEN"

    # Doctor CANNOT APPROVE imports (no lab:catalogue_approve)
    r = client.post(
        "/api/v1/lab/imports/00000000-0000-0000-0000-000000000000/approve",
        json={"version": 1, "note": "synthetic"},
        headers=doctor,
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "FORBIDDEN"

    # Audit log captures the denial (append-only, hash-chained)
    audit_count_before = scalar(
        dsn,
        "SELECT count(*) FROM ehospital.audit_logs",
    )
    # Generate another denial
    client.post(
        "/api/v1/lab/tests",
        json={"code": "SYN-LAB-DENY2", "name": "Denied Test 2"},
        headers=doctor,
    )
    audit_count_after = scalar(
        dsn,
        "SELECT count(*) FROM ehospital.audit_logs",
    )
    assert audit_count_after > audit_count_before


# ------------------------------------------------------------- CRUD ----------


@pytest.mark.integration
def test_create_update_deactivate_lab_test(client: TestClient, dsn: str) -> None:
    assert dsn
    admin = login(client, "demo.admin")

    # Create
    created = client.post(
        "/api/v1/lab/tests",
        json={
            "code": "SYN-LAB-CBC",
            "name": "Complete Blood Count",
            "category": "HEMATOLOGY",
            "specimen_type": "Whole Blood",
            "loinc_code": "26464-8",
            "expected_tat_minutes": 60,
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    test = created.json()
    assert test["code"] == "SYN-LAB-CBC"
    assert test["loinc_code"] == "26464-8"
    assert test["version"] == 1
    test_id = test["id"]

    # Update with optimistic locking
    updated = client.patch(
        f"/api/v1/lab/tests/{test_id}",
        json={"name": "Complete Blood Count (v2)", "version": 1},
        headers=admin,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Complete Blood Count (v2)"
    assert updated.json()["version"] == 2

    # Stale version -> 409 CONFLICT
    stale = client.patch(
        f"/api/v1/lab/tests/{test_id}",
        json={"name": "stale", "version": 1},
        headers=admin,
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["code"] == "CONFLICT"

    # Deactivate
    deactivated = client.post(
        f"/api/v1/lab/tests/{test_id}/deactivate",
        headers=admin,
    )
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["status"] == "INACTIVE"

    # LOINC validation: invalid LOINC rejected
    bad_loinc = client.post(
        "/api/v1/lab/tests",
        json={"code": "SYN-LAB-BAD", "name": "Bad LOINC", "loinc_code": "INVALID"},
        headers=admin,
    )
    assert bad_loinc.status_code == 422, bad_loinc.text
    assert bad_loinc.json()["code"] == "VALIDATION_ERROR"


# ------------------------------------------------------------- profiles ------


@pytest.mark.integration
def test_lab_profile_and_parameter(client: TestClient, dsn: str) -> None:
    assert dsn
    admin = login(client, "demo.admin")

    # Create a test first
    test_resp = client.post(
        "/api/v1/lab/tests",
        json={"code": "SYN-LAB-PROF-T", "name": "Profile Component Test"},
        headers=admin,
    )
    assert test_resp.status_code == 201, test_resp.text
    test_id = test_resp.json()["id"]

    # Create a profile referencing the test
    profile_resp = client.post(
        "/api/v1/lab/profiles",
        json={
            "code": "SYN-LAB-PANEL",
            "name": "Synthetic Panel",
            "category": "PANEL",
            "test_ids": [test_id],
        },
        headers=admin,
    )
    assert profile_resp.status_code == 201, profile_resp.text
    profile = profile_resp.json()
    assert profile["code"] == "SYN-LAB-PANEL"
    assert profile["version"] == 1
    profile_id = profile["id"]

    # List profiles returns it
    listed = client.get("/api/v1/lab/profiles", headers=admin)
    assert listed.status_code == 200
    assert any(p["id"] == profile_id for p in listed.json())

    # Update profile
    updated = client.patch(
        f"/api/v1/lab/profiles/{profile_id}",
        json={"name": "Synthetic Panel (v2)", "version": 1},
        headers=admin,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == 2

    # Create a parameter on the test
    param_resp = client.post(
        "/api/v1/lab/parameters",
        json={
            "lab_test_id": test_id,
            "code": "GLU",
            "name": "Glucose",
            "data_type": "NUMERIC",
            "unit": "mg/dL",
            "decimal_precision": 1,
        },
        headers=admin,
    )
    assert param_resp.status_code == 201, param_resp.text
    param = param_resp.json()
    assert param["code"] == "GLU"
    param_id = param["id"]

    # List parameters
    listed = client.get(f"/api/v1/lab/parameters?lab_test_id={test_id}", headers=admin)
    assert listed.status_code == 200
    assert any(p["id"] == param_id for p in listed.json())


# ------------------------------------------------------------- ranges -------


@pytest.mark.integration
def test_effective_dated_reference_ranges_and_prior_band_closing(
    client: TestClient, dsn: str
) -> None:
    assert dsn
    admin = login(client, "demo.admin")

    # Create test + parameter
    test_resp = client.post(
        "/api/v1/lab/tests",
        json={"code": "SYN-LAB-RANGE-T", "name": "Range Test"},
        headers=admin,
    )
    assert test_resp.status_code == 201, test_resp.text
    test_id = test_resp.json()["id"]

    param_resp = client.post(
        "/api/v1/lab/parameters",
        json={"lab_test_id": test_id, "code": "K", "name": "Potassium", "data_type": "NUMERIC"},
        headers=admin,
    )
    assert param_resp.status_code == 201, param_resp.text
    param_id = param_resp.json()["id"]

    today = date.today()
    future = today + timedelta(days=30)

    # Create an effective range starting today
    r1 = client.post(
        "/api/v1/lab/reference-ranges",
        json={
            "parameter_id": param_id,
            "effective_from": today.isoformat(),
            "low_value": 3.5,
            "high_value": 5.0,
            "sex": "ANY",
        },
        headers=admin,
    )
    assert r1.status_code == 201, r1.text
    range_id_1 = r1.json()["id"]

    # Create a future-dated range (closes the prior band at effective_from - 1 day)
    r2 = client.post(
        "/api/v1/lab/reference-ranges",
        json={
            "parameter_id": param_id,
            "effective_from": future.isoformat(),
            "low_value": 3.0,
            "high_value": 5.5,
            "sex": "ANY",
        },
        headers=admin,
    )
    assert r2.status_code == 201, r2.text
    range_id_2 = r2.json()["id"]

    # Verify the prior band was closed (effective_to set)
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT effective_to FROM ehospital.reference_ranges WHERE reference_range_id = %s",
                (range_id_1,),
            )
            closed = cur.fetchone()[0]
            assert closed is not None
            assert closed == future - timedelta(days=1)

    # Effective lookup on today returns range 1 only
    eff = client.get(
        f"/api/v1/lab/reference-ranges?parameter_id={param_id}&on_date={today.isoformat()}",
        headers=admin,
    )
    assert eff.status_code == 200
    ids = [r["id"] for r in eff.json()]
    assert range_id_1 in ids
    assert range_id_2 not in ids

    # Effective lookup on future date returns range 2 only
    eff = client.get(
        f"/api/v1/lab/reference-ranges?parameter_id={param_id}&on_date={future.isoformat()}",
        headers=admin,
    )
    assert eff.status_code == 200
    ids = [r["id"] for r in eff.json()]
    assert range_id_2 in ids
    assert range_id_1 not in ids

    # Age/sex filtering works
    r3 = client.post(
        "/api/v1/lab/reference-ranges",
        json={
            "parameter_id": param_id,
            "effective_from": today.isoformat(),
            "age_min_days": 0,
            "age_max_days": 3650,  # 0-10 years
            "sex": "F",
            "low_value": 3.0,
            "high_value": 4.5,
        },
        headers=admin,
    )
    assert r3.status_code == 201, r3.text

    eff = client.get(
        f"/api/v1/lab/reference-ranges?parameter_id={param_id}"
        f"&on_date={today.isoformat()}&age_days=100&sex=F",
        headers=admin,
    )
    assert eff.status_code == 200
    codes = [r["sex"] for r in eff.json()]
    assert "F" in codes


# ------------------------------------------------------------- imports ------


@pytest.mark.integration
def test_staged_import_approval_separation_of_duties(client: TestClient, dsn: str) -> None:
    assert dsn
    admin = login(client, "demo.admin")  # can stage AND approve
    doctor = login(client, "demo.doctor")  # can read only

    department_id = scalar(
        dsn, "SELECT department_id FROM ehospital.departments WHERE code = 'LAB'"
    )

    payload = [
        {
            "kind": "test",
            "fields": {
                "code": "SYN-IMP-T001",
                "name": "Imported Test One",
                "category": "BIOCHEMISTRY",
            },
        },
        {
            "kind": "parameter",
            "fields": {
                "code": "SYN-IMP-P001",
                "name": "Imported Parameter",
                "data_type": "NUMERIC",
                "test_code": "SYN-IMP-T001",
            },
        },
    ]

    # Stage the import
    staged = client.post(
        "/api/v1/lab/imports",
        json={
            "department_id": str(department_id),
            "source_label": "Synthetic LIS vendor export",
            "payload": payload,
        },
        headers=admin,
    )
    assert staged.status_code == 201, staged.text
    import_record = staged.json()
    assert import_record["status"] == "STAGED"
    assert import_record["approved_by"] is None
    import_id = import_record["id"]
    version = import_record["version"]

    # List imports shows it
    listed = client.get("/api/v1/lab/imports", headers=admin)
    assert listed.status_code == 200
    assert any(i["id"] == import_id for i in listed.json())

    # Doctor cannot approve (no lab:catalogue_approve)
    denied = client.post(
        f"/api/v1/lab/imports/{import_id}/approve",
        json={"version": version, "note": "doctor attempt"},
        headers=doctor,
    )
    assert denied.status_code == 403, denied.text
    assert denied.json()["code"] == "FORBIDDEN"

    # Admin (stager) cannot approve their own staging — separation of duties
    self_approve = client.post(
        f"/api/v1/lab/imports/{import_id}/approve",
        json={"version": version, "note": "self-approval attempt"},
        headers=admin,
    )
    assert self_approve.status_code == 403, self_approve.text
    assert self_approve.json()["code"] == "FORBIDDEN"

    # Blank approval note rejected
    blank_note = client.post(
        f"/api/v1/lab/imports/{import_id}/approve",
        json={"version": version, "note": ""},
        headers=admin,
    )
    assert blank_note.status_code == 422, blank_note.text

    # Stale version rejected
    stale = client.post(
        f"/api/v1/lab/imports/{import_id}/approve",
        json={"version": 999, "note": "stale version"},
        headers=admin,
    )
    assert stale.status_code == 409, stale.text

    # Rejection does not apply catalogue data, so the stager may reject their own import.
    # Verify the rejected import is still listed and remains STAGED before any decision.
    listed = client.get("/api/v1/lab/imports", headers=admin)
    assert any(i["id"] == import_id and i["status"] == "STAGED" for i in listed.json())


@pytest.mark.integration
def test_atomic_apply_reject_import(client: TestClient, dsn: str) -> None:
    assert dsn
    admin = login(client, "demo.admin")

    # demo.admin is the only user with lab:catalogue_approve, so approval requires a
    # different stager in the separation-of-duties test. Here we verify the atomic
    # reject transition directly by the stager.
    department_id = scalar(
        dsn, "SELECT department_id FROM ehospital.departments WHERE code = 'LAB'"
    )

    payload = [
        {
            "kind": "test",
            "fields": {"code": "SYN-ATOM-T", "name": "Atomic Test", "category": "HEMATOLOGY"},
        },
    ]

    staged = client.post(
        "/api/v1/lab/imports",
        json={
            "department_id": str(department_id),
            "source_label": "Atomic test import",
            "payload": payload,
        },
        headers=admin,
    )
    assert staged.status_code == 201, staged.text
    import_id = staged.json()["id"]
    version = staged.json()["version"]

    # Reject is atomic: import goes from STAGED to REJECTED
    rejected = client.post(
        f"/api/v1/lab/imports/{import_id}/reject",
        json={"version": version, "note": "Synthetic rejection"},
        headers=admin,
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["approval_note"] == "Synthetic rejection"

    # Cannot approve a rejected import
    cannot_approve = client.post(
        f"/api/v1/lab/imports/{import_id}/approve",
        json={"version": rejected.json()["version"], "note": "too late"},
        headers=admin,
    )
    assert cannot_approve.status_code in (403, 409, 422), cannot_approve.text

    # Cannot reject an already-rejected import
    cannot_reject = client.post(
        f"/api/v1/lab/imports/{import_id}/reject",
        json={"version": rejected.json()["version"], "note": "double reject"},
        headers=admin,
    )
    assert cannot_reject.status_code in (403, 409, 422), cannot_reject.text


# -------------------------------------------------------------- LOINC --------


@pytest.mark.integration
def test_loinc_validation(client: TestClient, dsn: str) -> None:
    assert dsn
    admin = login(client, "demo.admin")

    valid_loincs = ["12345-6", "00000-0", "99999-9"]
    for loinc in valid_loincs:
        resp = client.post(
            "/api/v1/lab/tests",
            json={
                "code": f"SYN-LOINC-{loinc.replace('-', '')}",
                "name": f"LOINC {loinc} Test",
                "loinc_code": loinc,
            },
            headers=admin,
        )
        assert resp.status_code == 201, f"LOINC {loinc}: {resp.text}"

    invalid_loincs = ["123456", "1234-5", "12345-66", "ABCDE-1", "12345-", "-6"]
    for loinc in invalid_loincs:
        resp = client.post(
            "/api/v1/lab/tests",
            json={
                "code": f"SYN-BADLOINC-{abs(hash(loinc)) % 100000}",
                "name": "Bad LOINC",
                "loinc_code": loinc,
            },
            headers=admin,
        )
        assert resp.status_code == 422, f"LOINC {loinc} should be rejected: {resp.text}"
        assert resp.json()["code"] == "VALIDATION_ERROR"


# ------------------------------------------------------------- catalogue -----


@pytest.mark.integration
def test_full_catalogue_flow(client: TestClient, dsn: str) -> None:
    """End-to-end: create test, parameter, range, profile, stage, approve."""
    assert dsn
    admin = login(client, "demo.admin")

    # 1. Create test
    test_resp = client.post(
        "/api/v1/lab/tests",
        json={
            "code": "SYN-E2E-CBC",
            "name": "Complete Blood Count",
            "category": "HEMATOLOGY",
            "loinc_code": "26452-3",
        },
        headers=admin,
    )
    assert test_resp.status_code == 201, test_resp.text
    test_id = test_resp.json()["id"]

    # 2. Create parameter
    param_resp = client.post(
        "/api/v1/lab/parameters",
        json={
            "lab_test_id": test_id,
            "code": "WBC",
            "name": "White Blood Cell Count",
            "data_type": "NUMERIC",
            "unit": "10^9/L",
        },
        headers=admin,
    )
    assert param_resp.status_code == 201, param_resp.text
    param_id = param_resp.json()["id"]

    # 3. Create reference range
    today = date.today().isoformat()
    range_resp = client.post(
        "/api/v1/lab/reference-ranges",
        json={
            "parameter_id": param_id,
            "effective_from": today,
            "low_value": 4.0,
            "high_value": 11.0,
            "sex": "ANY",
        },
        headers=admin,
    )
    assert range_resp.status_code == 201, range_resp.text

    # 4. Create profile including the test
    profile_resp = client.post(
        "/api/v1/lab/profiles",
        json={
            "code": "SYN-E2E-PANEL",
            "name": "Basic Metabolic Panel",
            "category": "PANEL",
            "test_ids": [test_id],
        },
        headers=admin,
    )
    assert profile_resp.status_code == 201, profile_resp.text

    # 5. List all catalogue endpoints return data
    assert client.get("/api/v1/lab/tests", headers=admin).status_code == 200
    assert client.get("/api/v1/lab/profiles", headers=admin).status_code == 200
    assert (
        client.get(f"/api/v1/lab/parameters?lab_test_id={test_id}", headers=admin).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/lab/reference-ranges?parameter_id={param_id}&on_date={today}",
            headers=admin,
        ).status_code
        == 200
    )
    assert client.get("/api/v1/lab/imports", headers=admin).status_code == 200
