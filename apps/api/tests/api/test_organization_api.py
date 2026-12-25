"""HTTP-level tests for the Organization API (ADM-001..ADM-004).

Dependencies are overridden with in-memory repositories so routing, auth,
permission checks, the error envelope and services are exercised without
PostgreSQL. PostgreSQL-specific SQL is covered in ``tests/integration``.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from ehospital.main import create_app
from ehospital.modules.identity.api.dependencies import (
    CurrentUser,
    get_audit_writer,
    get_current_user,
    get_db,
)
from ehospital.modules.organization.api.dependencies import (
    get_catalog_service,
    get_hospital_admin_service,
    get_workforce_service,
)
from ehospital.modules.organization.api.schemas import DoctorResponse
from ehospital.modules.organization.application.services.catalog_service import (
    ServiceCatalogService,
)
from ehospital.modules.organization.application.services.hospital_admin_service import (
    HospitalAdminService,
)
from ehospital.modules.organization.application.services.workforce_service import (
    WorkforceService,
)
from org_fakes import (
    ALL_ORG_PERMS,
    BRANCH,
    HOSPITAL,
    OTHER_BRANCH,
    OTHER_HOSPITAL,
    USER,
    MemoryAuditWriter,
    MemoryBranchRepository,
    MemoryDepartmentRepository,
    MemoryDoctorRepository,
    MemoryHospitalRepository,
    MemoryServicePriceRepository,
    MemoryServiceRepository,
    MemoryStaffRepository,
    MemoryUserDirectory,
    make_branch,
    make_hospital,
)


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        return None

    def close(self) -> None:
        return None


class ApiWorld:
    def __init__(self) -> None:
        self.app = create_app()
        self.session = FakeSession()
        self.audit = MemoryAuditWriter()
        self.hospitals = MemoryHospitalRepository()
        self.branches = MemoryBranchRepository()
        self.departments = MemoryDepartmentRepository()
        self.staff = MemoryStaffRepository()
        self.doctors = MemoryDoctorRepository()
        self.services = MemoryServiceRepository()
        self.prices = MemoryServicePriceRepository()
        self.users = MemoryUserDirectory()
        self.hospitals.hospitals[HOSPITAL] = make_hospital()
        self.hospitals.hospitals[OTHER_HOSPITAL] = make_hospital(OTHER_HOSPITAL)
        self.branches.branches[BRANCH] = make_branch()
        self.branches.branches[OTHER_BRANCH] = make_branch(OTHER_BRANCH, OTHER_HOSPITAL)
        self.admin = HospitalAdminService(
            hospital_repo=self.hospitals,
            branch_repo=self.branches,
            department_repo=self.departments,
            user_directory=self.users,
            audit_writer=self.audit,
        )
        self.workforce = WorkforceService(
            staff_repo=self.staff,
            doctor_repo=self.doctors,
            branch_repo=self.branches,
            department_repo=self.departments,
            audit_writer=self.audit,
        )
        self.catalog = ServiceCatalogService(
            service_repo=self.services,
            price_repo=self.prices,
            branch_repo=self.branches,
            department_repo=self.departments,
            audit_writer=self.audit,
        )
        self.current = CurrentUser(
            user_id=USER,
            session_id=uuid4(),
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            roles=["hospital_admin"],
            permissions=ALL_ORG_PERMS,
        )
        self._override()
        self.client = TestClient(self.app)

    def _override(self) -> None:
        def _db() -> Iterator[FakeSession]:
            yield self.session

        self.app.dependency_overrides[get_db] = _db
        self.app.dependency_overrides[get_audit_writer] = lambda: self.audit
        self.app.dependency_overrides[get_current_user] = lambda: self.current
        self.app.dependency_overrides[get_hospital_admin_service] = lambda: self.admin
        self.app.dependency_overrides[get_workforce_service] = lambda: self.workforce
        self.app.dependency_overrides[get_catalog_service] = lambda: self.catalog

    def as_permissions(self, permissions: frozenset[str]) -> None:
        self.current = CurrentUser(
            user_id=USER,
            session_id=uuid4(),
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            roles=["hospital_admin"],
            permissions=permissions,
        )

    def as_hospital(self, hospital_id: UUID, branch_id: UUID) -> None:
        self.current = CurrentUser(
            user_id=USER,
            session_id=uuid4(),
            hospital_id=hospital_id,
            branch_id=branch_id,
            roles=["hospital_admin"],
            permissions=ALL_ORG_PERMS,
        )


@pytest.fixture
def world() -> ApiWorld:
    return ApiWorld()


def _assert_envelope(response: Any, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body: dict[str, Any] = response.json()
    assert body["code"] == code
    assert body["message"]
    assert body["correlation_id"]
    return body


# ------------------------------------------------------------------ auth & permissions


def test_missing_token_is_unauthenticated() -> None:
    app = create_app()
    client = TestClient(app)
    response = client.get("/api/v1/organization/hospital")
    _assert_envelope(response, 401, "UNAUTHENTICATED")


def test_permission_denied_is_403_and_audited(world: ApiWorld) -> None:
    world.as_permissions(frozenset())
    response = world.client.get("/api/v1/organization/hospital")
    _assert_envelope(response, 403, "FORBIDDEN")
    actions = [event.action for event in world.audit.events]
    assert "access:denied" in actions
    event = world.audit.events[-1]
    assert event.reason is not None and "organization:read" in event.reason


def test_read_only_actor_cannot_mutate(world: ApiWorld) -> None:
    world.as_permissions(frozenset({"organization:read"}))
    assert world.client.get("/api/v1/organization/branches").status_code == 200
    response = world.client.post(
        "/api/v1/organization/branches", json={"code": "B2", "name": "Branch 2"}
    )
    _assert_envelope(response, 403, "FORBIDDEN")


def test_password_change_required_blocks_endpoints(world: ApiWorld) -> None:
    world.current = CurrentUser(
        user_id=USER,
        session_id=uuid4(),
        hospital_id=HOSPITAL,
        branch_id=BRANCH,
        roles=["hospital_admin"],
        permissions=ALL_ORG_PERMS,
        must_change_password=True,
    )
    response = world.client.get("/api/v1/organization/hospital")
    _assert_envelope(response, 403, "PASSWORD_CHANGE_REQUIRED")


# ------------------------------------------------------------------ hospital & settings


def test_hospital_profile_read_and_update(world: ApiWorld) -> None:
    body = world.client.get("/api/v1/organization/hospital").json()
    assert body["id"] == str(HOSPITAL)
    assert body["settings_version"] == 1
    response = world.client.patch(
        "/api/v1/organization/hospital/profile",
        json={
            "name": "City General Hospital",
            "email": "info@city.example.pk",
            "website": "https://city.example.pk",
            "registration_no": "REG-77",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["name"] == "City General Hospital"
    assert data["currency_code"] == "PKR"
    assert world.audit.events[-1].action == "hospital:profile_update"


def test_hospital_profile_invalid_email_is_validation_error(world: ApiWorld) -> None:
    response = world.client.patch(
        "/api/v1/organization/hospital/profile",
        json={"name": "City", "email": "bad-email"},
    )
    _assert_envelope(response, 422, "VALIDATION_ERROR")
    assert world.audit.events == []


def test_hospital_settings_update_version_and_history(world: ApiWorld) -> None:
    settings = {
        "date_format": "DD-MMM-YYYY",
        "invoice_format": "A4",
        "receipt_format": "A4",
        "token_prefix": "Q",
        "notification_channels": ["INAPP", "SMS"],
        "queue_priority_categories": ["EMERGENCY"],
    }
    response = world.client.put(
        "/api/v1/organization/hospital/settings",
        json={"settings": settings, "expected_version": 1, "reason": "QMS go-live"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["version"] == 2
    assert response.json()["settings"]["token_prefix"] == "Q"
    history = world.client.get("/api/v1/organization/hospital/settings/history").json()
    assert len(history) == 1
    assert history[0]["version"] == 2
    assert history[0]["reason"] == "QMS go-live"
    stale = world.client.put(
        "/api/v1/organization/hospital/settings",
        json={"settings": settings, "expected_version": 1},
    )
    _assert_envelope(stale, 409, "CONFLICT")


def test_hospital_settings_reject_unknown_channel(world: ApiWorld) -> None:
    response = world.client.put(
        "/api/v1/organization/hospital/settings",
        json={
            "settings": {
                "notification_channels": ["PIGEON"],
            }
        },
    )
    _assert_envelope(response, 422, "VALIDATION_ERROR")


# ------------------------------------------------------------------ branches & departments


def test_branch_endpoints(world: ApiWorld) -> None:
    created = world.client.post(
        "/api/v1/organization/branches",
        json={"code": "city", "name": "City Campus", "address": "Road 1"},
    )
    assert created.status_code == 201, created.text
    branch = created.json()
    assert branch["code"] == "CITY"
    assert branch["status"] == "ACTIVE"
    duplicate = world.client.post(
        "/api/v1/organization/branches", json={"code": "CITY", "name": "Dup"}
    )
    _assert_envelope(duplicate, 409, "CONFLICT")
    updated = world.client.patch(
        f"/api/v1/organization/branches/{branch['id']}",
        json={"name": "City Campus II", "phone": "021-1234567"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "City Campus II"
    assert len(world.client.get("/api/v1/organization/branches").json()) == 2
    own = world.client.post(f"/api/v1/organization/branches/{BRANCH}/deactivate")
    _assert_envelope(own, 409, "CONFLICT")
    other = world.client.patch(
        f"/api/v1/organization/branches/{OTHER_BRANCH}", json={"name": "Hijack"}
    )
    _assert_envelope(other, 404, "NOT_FOUND")
    deactivated = world.client.post(f"/api/v1/organization/branches/{branch['id']}/deactivate")
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "INACTIVE"


def test_branch_validation_envelope(world: ApiWorld) -> None:
    response = world.client.post(
        "/api/v1/organization/branches", json={"code": "bad code!", "name": "X"}
    )
    _assert_envelope(response, 422, "VALIDATION_ERROR")


def test_department_lifecycle_and_in_use_removal(world: ApiWorld) -> None:
    created = world.client.post(
        "/api/v1/organization/departments",
        json={
            "branch_id": str(BRANCH),
            "code": "MED",
            "name": "Medicine",
            "opd_days": ["MON", "WED"],
            "operating_hours": {"MON": "09:00-13:00"},
        },
    )
    assert created.status_code == 201, created.text
    dept = created.json()
    assert dept["code"] == "MED"
    assert dept["opd_days"] == ["MON", "WED"]
    listed = world.client.get(f"/api/v1/organization/departments?branch_id={BRANCH}").json()
    assert len(listed) == 1
    patched = world.client.patch(
        f"/api/v1/organization/departments/{dept['id']}",
        json={"name": "Internal Medicine", "opd_days": ["TUE"], "operating_hours": {}},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Internal Medicine"
    duplicate = world.client.post(
        "/api/v1/organization/departments",
        json={"branch_id": str(BRANCH), "code": "MED", "name": "Dup"},
    )
    _assert_envelope(duplicate, 409, "CONFLICT")
    world.departments.in_use.add(UUID(dept["id"]))
    response = world.client.delete(f"/api/v1/organization/departments/{dept['id']}")
    _assert_envelope(response, 409, "CONFLICT")
    deactivated = world.client.post(f"/api/v1/organization/departments/{dept['id']}/deactivate")
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "INACTIVE"
    # Unused department may be deleted outright.
    unused = world.client.post(
        "/api/v1/organization/departments",
        json={"branch_id": str(BRANCH), "code": "ENT", "name": "ENT"},
    ).json()
    deleted = world.client.delete(f"/api/v1/organization/departments/{unused['id']}")
    assert deleted.status_code == 204
    assert world.audit.events[-1].action == "department:delete"


def test_department_head_must_belong_to_hospital(world: ApiWorld) -> None:
    response = world.client.post(
        "/api/v1/organization/departments",
        json={
            "branch_id": str(BRANCH),
            "code": "CARD",
            "name": "Cardiology",
            "head_user_id": str(uuid4()),
        },
    )
    _assert_envelope(response, 422, "VALIDATION_ERROR")


# ------------------------------------------------------------------ staff, doctors, alerts


def test_staff_and_doctor_endpoints(world: ApiWorld) -> None:
    staff_response = world.client.post(
        "/api/v1/organization/staff",
        json={
            "branch_id": str(BRANCH),
            "employee_no": "emp-100",
            "full_name": "Dr Ayesha Khan",
            "cnic": "35202-1234567-1",
            "designation": "Consultant",
        },
    )
    assert staff_response.status_code == 201, staff_response.text
    staff = staff_response.json()
    assert staff["cnic_last4"] == "5671"
    assert "cnic" not in staff
    dup = world.client.post(
        "/api/v1/organization/staff",
        json={"branch_id": str(BRANCH), "employee_no": "EMP-100", "full_name": "Dup"},
    )
    _assert_envelope(dup, 409, "CONFLICT")
    today = datetime.now(UTC).date()
    doctor_response = world.client.post(
        "/api/v1/organization/doctors",
        json={
            "staff_id": staff["id"],
            "registration_no": "PMC-555",
            "credential_expiry": (today + timedelta(days=10)).isoformat(),
            "specialty": "Medicine",
            "consultation_fee": "2500.50",
        },
    )
    assert doctor_response.status_code == 201, doctor_response.text
    doctor = doctor_response.json()
    assert doctor["consultation_fee"] == "2500.50"
    alerts = world.client.get("/api/v1/organization/doctors/credential-alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["doctor_id"] == doctor["id"]
    assert alerts[0]["status"] == "EXPIRING"
    outside_window = world.client.get(
        "/api/v1/organization/doctors/credential-alerts?on_date="
        f"{(today - timedelta(days=30)).isoformat()}"
    ).json()
    assert outside_window == []
    patched = world.client.patch(
        f"/api/v1/organization/doctors/{doctor['id']}",
        json={
            "registration_no": "PMC-556",
            "credential_expiry": (today + timedelta(days=400)).isoformat(),
            "consultation_fee": "3000",
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["registration_no"] == "PMC-556"
    deactivated = world.client.post(f"/api/v1/organization/staff/{staff['id']}/deactivate")
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "INACTIVE"


def test_doctor_response_accepts_null_credential_expiry() -> None:
    """A legacy doctor row with a NULL credential_expiry must not 422 the list.

    The database column is nullable, so the response schema must tolerate a
    missing value instead of failing the whole doctors endpoint with 422.
    """
    response = DoctorResponse.model_validate(
        {
            "id": uuid4(),
            "staff_id": uuid4(),
            "registration_no": "PMC-NULL",
            "specialty": "Medicine",
            "qualification": None,
            "consultation_fee": Decimal("1500.00"),
            "credential_expiry": None,
            "credential_alert_days": 30,
            "status": "ACTIVE",
        }
    )
    assert response.credential_expiry is None


def test_staff_duplicate_cnic_and_bad_cnic(world: ApiWorld) -> None:
    payload = {
        "branch_id": str(BRANCH),
        "employee_no": "EMP-1",
        "full_name": "A",
        "cnic": "3520212345671",
    }
    assert world.client.post("/api/v1/organization/staff", json=payload).status_code == 201
    dup = world.client.post("/api/v1/organization/staff", json={**payload, "employee_no": "EMP-2"})
    _assert_envelope(dup, 409, "CONFLICT")
    bad = world.client.post(
        "/api/v1/organization/staff", json={**payload, "employee_no": "EMP-3", "cnic": "123"}
    )
    _assert_envelope(bad, 422, "VALIDATION_ERROR")


# ------------------------------------------------------------------ catalog & pricing


def test_service_catalog_and_price_history_endpoints(world: ApiWorld) -> None:
    created = world.client.post(
        "/api/v1/organization/services",
        json={"code": "cons-opd", "name": "OPD Consultation", "category": "consultation"},
    )
    assert created.status_code == 201, created.text
    service = created.json()
    assert service["code"] == "CONS-OPD"
    assert service["category"] == "CONSULTATION"
    service_id = service["id"]

    first = world.client.post(
        f"/api/v1/organization/services/{service_id}/prices",
        json={
            "branch_id": str(BRANCH),
            "payer_code": "SELF",
            "amount": "1500.00",
            "effective_from": "2026-01-01",
            "reason": "Initial tariff",
        },
    )
    assert first.status_code == 201, first.text
    assert first.json()["amount"] == "1500.00"
    stale_from = world.client.post(
        f"/api/v1/organization/services/{service_id}/prices",
        json={
            "branch_id": str(BRANCH),
            "payer_code": "SELF",
            "amount": "1600.00",
            "effective_from": "2026-01-01",
            "reason": "Backdated",
        },
    )
    _assert_envelope(stale_from, 409, "CONFLICT")
    second = world.client.post(
        f"/api/v1/organization/services/{service_id}/prices",
        json={
            "branch_id": str(BRANCH),
            "payer_code": "SELF",
            "amount": "1800.00",
            "effective_from": "2026-07-01",
            "reason": "Annual revision",
        },
    )
    assert second.status_code == 201, second.text
    history = world.client.get(f"/api/v1/organization/services/{service_id}/prices").json()
    assert len(history) == 2
    assert history[0]["effective_from"] == "2026-07-01"
    assert history[0]["effective_to"] is None
    assert history[1]["effective_to"] == "2026-07-01"
    assert history[1]["amount"] == "1500.00"
    resolved = world.client.get(
        f"/api/v1/organization/services/{service_id}/price"
        f"?branch_id={BRANCH}&payer_code=SELF&on_date=2026-06-30"
    ).json()
    assert resolved["amount"] == "1500.00"
    resolved_new = world.client.get(
        f"/api/v1/organization/services/{service_id}/price"
        f"?branch_id={BRANCH}&payer_code=SELF&on_date=2026-07-01"
    ).json()
    assert resolved_new["amount"] == "1800.00"
    missing = world.client.get(
        f"/api/v1/organization/services/{service_id}/price"
        f"?branch_id={BRANCH}&payer_code=SELF&on_date=2025-12-31"
    )
    assert missing.status_code == 200
    assert missing.json() is None
    # History rows are immutable: the closed price keeps its original amount.
    assert world.audit.events[-1].action == "service_price:add"


def test_service_price_validation_errors(world: ApiWorld) -> None:
    service = world.client.post(
        "/api/v1/organization/services",
        json={"code": "LAB-CBC", "name": "CBC", "category": "LAB"},
    ).json()
    too_precise = world.client.post(
        f"/api/v1/organization/services/{service['id']}/prices",
        json={
            "branch_id": str(BRANCH),
            "payer_code": "SELF",
            "amount": "10.001",
            "effective_from": "2026-01-01",
            "reason": "x",
        },
    )
    _assert_envelope(too_precise, 422, "VALIDATION_ERROR")
    negative = world.client.post(
        f"/api/v1/organization/services/{service['id']}/prices",
        json={
            "branch_id": str(BRANCH),
            "payer_code": "SELF",
            "amount": "-1",
            "effective_from": "2026-01-01",
            "reason": "x",
        },
    )
    _assert_envelope(negative, 422, "VALIDATION_ERROR")


def test_service_lifecycle_and_in_use_delete(world: ApiWorld) -> None:
    service = world.client.post(
        "/api/v1/organization/services",
        json={"code": "PROC-1", "name": "Dressing", "category": "PROCEDURE"},
    ).json()
    service_id = service["id"]
    patched = world.client.patch(
        f"/api/v1/organization/services/{service_id}",
        json={"name": "Wound Dressing", "category": "PROCEDURE", "tax_applicable": True},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["tax_applicable"] is True
    assert len(world.client.get("/api/v1/organization/services?category=PROCEDURE").json()) == 1
    world.services.in_use.add(UUID(service_id))
    blocked = world.client.delete(f"/api/v1/organization/services/{service_id}")
    _assert_envelope(blocked, 409, "CONFLICT")
    deactivated = world.client.post(f"/api/v1/organization/services/{service_id}/deactivate")
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "INACTIVE"
    inactive = world.client.get("/api/v1/organization/services?status=INACTIVE").json()
    assert [row["id"] for row in inactive] == [service_id]


def test_cross_tenant_isolation_is_404(world: ApiWorld) -> None:
    service = world.client.post(
        "/api/v1/organization/services",
        json={"code": "CONS-X", "name": "Consultation", "category": "CONSULTATION"},
    ).json()
    dept = world.client.post(
        "/api/v1/organization/departments",
        json={"branch_id": str(BRANCH), "code": "MED", "name": "Medicine"},
    ).json()
    staff = world.client.post(
        "/api/v1/organization/staff",
        json={"branch_id": str(BRANCH), "employee_no": "E-1", "full_name": "Dr X"},
    ).json()
    doctor = world.client.post(
        "/api/v1/organization/doctors",
        json={
            "staff_id": staff["id"],
            "registration_no": "PMC-9",
            "credential_expiry": date(2027, 1, 1).isoformat(),
        },
    ).json()
    # Switch to a different hospital's administrator.
    world.as_hospital(OTHER_HOSPITAL, OTHER_BRANCH)
    assert world.client.get("/api/v1/organization/hospital").json()["id"] == str(OTHER_HOSPITAL)
    assert world.client.get("/api/v1/organization/departments").json() == []
    assert world.client.get("/api/v1/organization/staff").json() == []
    assert world.client.get("/api/v1/organization/doctors").json() == []
    assert world.client.get("/api/v1/organization/services").json() == []
    for method, path, body in [
        ("patch", f"/api/v1/organization/departments/{dept['id']}", {"name": "Hijack"}),
        ("post", f"/api/v1/organization/departments/{dept['id']}/deactivate", None),
        ("delete", f"/api/v1/organization/departments/{dept['id']}", None),
        ("patch", f"/api/v1/organization/staff/{staff['id']}", {"full_name": "Hijack"}),
        ("post", f"/api/v1/organization/staff/{staff['id']}/deactivate", None),
        (
            "patch",
            f"/api/v1/organization/doctors/{doctor['id']}",
            {
                "registration_no": "HACK",
                "credential_expiry": "2027-01-01",
            },
        ),
        ("post", f"/api/v1/organization/doctors/{doctor['id']}/deactivate", None),
        (
            "patch",
            f"/api/v1/organization/services/{service['id']}",
            {
                "name": "Hijack",
                "category": "OTHER",
            },
        ),
        ("post", f"/api/v1/organization/services/{service['id']}/deactivate", None),
        ("delete", f"/api/v1/organization/services/{service['id']}", None),
        ("get", f"/api/v1/organization/services/{service['id']}/prices", None),
        (
            "post",
            f"/api/v1/organization/services/{service['id']}/prices",
            {
                "branch_id": str(OTHER_BRANCH),
                "payer_code": "SELF",
                "amount": "1.00",
                "effective_from": "2026-01-01",
                "reason": "x",
            },
        ),
    ]:
        kwargs: dict[str, Any] = {"json": body} if body is not None else {}
        response = getattr(world.client, method)(path, **kwargs)
        _assert_envelope(response, 404, "NOT_FOUND")
    # Another tenant cannot price a service into their own branch either.
    world.as_hospital(HOSPITAL, BRANCH)
    foreign_price = world.client.post(
        f"/api/v1/organization/services/{service['id']}/prices",
        json={
            "branch_id": str(OTHER_BRANCH),
            "payer_code": "SELF",
            "amount": "1.00",
            "effective_from": "2026-01-01",
            "reason": "x",
        },
    )
    _assert_envelope(foreign_price, 404, "NOT_FOUND")
