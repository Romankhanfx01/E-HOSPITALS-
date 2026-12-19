"""HTTP-level tests for the Patient API (REC-001..REC-008).

Dependencies are overridden with in-memory repositories so routing, auth,
permission checks, the error envelope and services are exercised without
PostgreSQL. PostgreSQL-specific SQL is covered in ``tests/integration``.
"""

from __future__ import annotations

from collections.abc import Iterator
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
from ehospital.modules.patient.api.dependencies import (
    get_access_service,
    get_consent_service,
    get_patient_service,
)
from ehospital.modules.patient.application.services.access_service import PatientAccessService
from ehospital.modules.patient.application.services.consent_service import ConsentService
from ehospital.modules.patient.application.services.patient_service import PatientService
from ehospital.modules.patient.domain.value_objects import CNIC
from ehospital.shared.field_crypto import search_hash
from org_fakes import MemoryAuditWriter
from patient_fakes import (
    ALL_PATIENT_PERMS,
    BRANCH,
    HOSPITAL,
    OTHER_BRANCH,
    OTHER_HOSPITAL,
    USER,
    MemoryAuditDerivedTimelineRepository,
    MemoryBranchDirectory,
    MemoryBreakGlassRepository,
    MemoryCareRelationshipRepository,
    MemoryConsentRepository,
    MemoryMrnSequenceRepository,
    MemoryOutboxRepository,
    MemoryPatientIdentifierRepository,
    MemoryPatientRepository,
    make_patient,
)

CNIC_A = "35202-1234567-9"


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
        self.patients = MemoryPatientRepository()
        self.sequences = MemoryMrnSequenceRepository()
        self.identifiers = MemoryPatientIdentifierRepository(self.patients)
        self.consents = MemoryConsentRepository()
        self.care = MemoryCareRelationshipRepository()
        self.breaks = MemoryBreakGlassRepository()
        self.outbox = MemoryOutboxRepository()
        self.timeline = MemoryAuditDerivedTimelineRepository(self.audit)
        self.branches = MemoryBranchDirectory(
            active=frozenset({(HOSPITAL, BRANCH), (OTHER_HOSPITAL, OTHER_BRANCH)})
        )
        self.patient_service = PatientService(
            patient_repo=self.patients,
            mrn_repo=self.sequences,
            identifier_repo=self.identifiers,
            audit_writer=self.audit,
            timeline_repo=self.timeline,
            outbox=self.outbox,
            branch_directory=self.branches,
        )
        self.consent_service = ConsentService(
            patient_repo=self.patients,
            consent_repo=self.consents,
            audit_writer=self.audit,
            outbox=self.outbox,
        )
        self.access_service = PatientAccessService(
            patient_repo=self.patients,
            care_repo=self.care,
            break_glass_repo=self.breaks,
            audit_writer=self.audit,
        )
        self.current = CurrentUser(
            user_id=USER,
            session_id=uuid4(),
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            roles=["hospital_admin"],
            permissions=ALL_PATIENT_PERMS,
        )
        self._override()
        self.client = TestClient(self.app)

    def _override(self) -> None:
        def _db() -> Iterator[FakeSession]:
            yield self.session

        self.app.dependency_overrides[get_db] = _db
        self.app.dependency_overrides[get_audit_writer] = lambda: self.audit
        self.app.dependency_overrides[get_current_user] = lambda: self.current
        self.app.dependency_overrides[get_patient_service] = lambda: self.patient_service
        self.app.dependency_overrides[get_consent_service] = lambda: self.consent_service
        self.app.dependency_overrides[get_access_service] = lambda: self.access_service

    def as_permissions(self, permissions: frozenset[str]) -> None:
        self.current = CurrentUser(
            user_id=USER,
            session_id=uuid4(),
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            roles=["receptionist"],
            permissions=permissions,
        )

    def as_hospital(self, hospital_id: UUID) -> None:
        self.current = CurrentUser(
            user_id=USER,
            session_id=uuid4(),
            hospital_id=hospital_id,
            branch_id=BRANCH,
            roles=["hospital_admin"],
            permissions=ALL_PATIENT_PERMS,
        )

    def register_payload(self, **overrides: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "branch_id": str(BRANCH),
            "full_name": "Synthetic Adult",
            "gender": "F",
            "date_of_birth": "1990-01-01",
            "cnic": CNIC_A,
        }
        payload.update(overrides)
        return payload


@pytest.fixture
def world() -> ApiWorld:
    return ApiWorld()


def test_search_requires_patient_read_permission(world: ApiWorld) -> None:
    world.as_permissions(frozenset({"organization:manage"}))
    response = world.client.get("/api/v1/patients/search", params={"q": "Synthetic"})
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
    assert any(e.action == "access:denied" for e in world.audit.events)
    assert world.session.commits == 1


def test_password_change_required_blocks_patient_access(world: ApiWorld) -> None:
    world.current = CurrentUser(
        user_id=USER,
        session_id=uuid4(),
        hospital_id=HOSPITAL,
        branch_id=BRANCH,
        roles=["receptionist"],
        permissions=ALL_PATIENT_PERMS,
        must_change_password=True,
    )
    response = world.client.get("/api/v1/patients/search", params={"q": "Synthetic"})
    assert response.status_code == 403
    assert response.json()["code"] == "PASSWORD_CHANGE_REQUIRED"


def test_register_returns_201_and_masks_identifiers(world: ApiWorld) -> None:
    response = world.client.post("/api/v1/patients/", json=world.register_payload())
    assert response.status_code == 201
    body = response.json()
    assert body["mrn"].startswith("AAAA-")
    assert body["cnic_last4"] == "5679"
    assert body["full_name"] == "Synthetic Adult"
    assert "3520212345679" not in response.text
    assert body["consents"] == []


def test_register_duplicate_cnic_returns_409_without_leaking(world: ApiWorld) -> None:
    world.client.post("/api/v1/patients/", json=world.register_payload())
    response = world.client.post(
        "/api/v1/patients/", json=world.register_payload(full_name="Duplicate Person")
    )
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "CONFLICT"
    assert "Duplicate Person" not in response.text


def test_search_returns_only_minimum_identifiers(world: ApiWorld) -> None:
    world.client.post("/api/v1/patients/", json=world.register_payload())
    response = world.client.get("/api/v1/patients/search", params={"q": "Synthetic"})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert set(item) == {
        "id",
        "mrn",
        "full_name",
        "age",
        "gender",
        "father_name",
        "mobile_last4",
        "status",
        "is_temporary",
    }
    assert "cnic_last4" not in item and "cnic" not in item


def test_search_never_returns_other_hospital_patients(world: ApiWorld) -> None:
    world.patients.add(make_patient(hospital_id=OTHER_HOSPITAL, full_name="Synthetic Foreign"))
    response = world.client.get("/api/v1/patients/search", params={"q": "Synthetic"})
    assert response.status_code == 200
    assert response.json()["items"] == []


def test_get_patient_returns_profile_and_cross_tenant_is_404(world: ApiWorld) -> None:
    created = world.client.post("/api/v1/patients/", json=world.register_payload()).json()
    response = world.client.get(f"/api/v1/patients/{created['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]
    assert response.json()["cnic_last4"] == "5679"

    foreign = make_patient(hospital_id=OTHER_HOSPITAL, sequence=8)
    world.patients.add(foreign)
    response = world.client.get(f"/api/v1/patients/{foreign.id}")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_validation_failure_uses_envelope_and_never_echoes_input(world: ApiWorld) -> None:
    response = world.client.post(
        "/api/v1/patients/",
        json=world.register_payload(full_name="", cnic="SECRET-RAW-CNIC-VALUE"),
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert "SECRET-RAW-CNIC-VALUE" not in response.text


@pytest.mark.parametrize(
    "hostile",
    [
        "'; DROP TABLE patients;--",
        "<script>alert('xss')</script>",
        "SECRET-RAW-CNIC-VALUE",
        "x" * 5000,
        "35202-1234567-9",
    ],
)
def test_hostile_registration_input_never_echoed(world: ApiWorld, hostile: str) -> None:
    response = world.client.post(
        "/api/v1/patients/",
        json=world.register_payload(full_name=hostile, cnic="BAD-CNIC"),
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert hostile not in response.text


def test_minor_without_guardian_is_rejected(world: ApiWorld) -> None:
    response = world.client.post(
        "/api/v1/patients/",
        json=world.register_payload(date_of_birth="2020-01-01", cnic=None),
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_temporary_patient_requires_emergency_permission(world: ApiWorld) -> None:
    payload = {
        "branch_id": str(BRANCH),
        "estimated_age": 40,
        "gender": "U",
        "distinguishing_notes": "Unidentified, synthetic",
    }
    world.as_permissions(frozenset({"patient:read", "patient:write"}))
    assert world.client.post("/api/v1/patients/temporary", json=payload).status_code == 403
    world.as_permissions(ALL_PATIENT_PERMS)
    response = world.client.post("/api/v1/patients/temporary", json=payload)
    assert response.status_code == 201
    body = response.json()
    assert body["is_temporary"] is True and body["status"] == "TEMPORARY"


def test_update_patient_audits_reason_and_rejects_stale_version(world: ApiWorld) -> None:
    created = world.client.post("/api/v1/patients/", json=world.register_payload()).json()
    url = f"/api/v1/patients/{created['id']}"
    response = world.client.patch(
        url,
        json={
            "full_name": "Synthetic Renamed",
            "city": "Karachi",
            "version": 1,
            "reason": "Spelling correction",
        },
    )
    assert response.status_code == 200
    assert response.json()["version"] == 2
    event = world.audit.events[-1]
    assert event.action == "patient:demographics_update"
    assert event.reason == "Spelling correction"

    stale = world.client.patch(
        url,
        json={"full_name": "Stale", "version": 1, "reason": "stale"},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "CONFLICT"


def test_record_consent_and_read_it_back(world: ApiWorld) -> None:
    created = world.client.post("/api/v1/patients/", json=world.register_payload()).json()
    url = f"/api/v1/patients/{created['id']}/consents"
    response = world.client.post(
        url,
        json={"treatment": True, "sms": True, "whatsapp": False, "data_sharing": False},
    )
    assert response.status_code == 200
    consents = response.json()["consents"]
    assert len(consents) == 1
    assert consents[0]["treatment"] is True and consents[0]["captured_by"] == str(USER)
    fetched = world.client.get(f"/api/v1/patients/{created['id']}").json()
    assert len(fetched["consents"]) == 1


def test_break_glass_requires_a_reason(world: ApiWorld) -> None:
    created = world.client.post("/api/v1/patients/", json=world.register_payload()).json()
    url = f"/api/v1/patients/{created['id']}/break-glass"
    blank = world.client.post(url, json={"reason": ""})
    assert blank.status_code == 422
    response = world.client.post(url, json={"reason": "Emergency treatment required"})
    assert response.status_code == 200
    body = response.json()
    assert body["reason"] == "Emergency treatment required"
    assert body["audited"] is True
    assert body["granted_until"]
    assert any(e.action == "break_glass:access" for e in world.audit.events)


def test_merge_requires_dual_permission(world: ApiWorld) -> None:
    first = world.client.post("/api/v1/patients/", json=world.register_payload()).json()
    second = world.client.post(
        "/api/v1/patients/",
        json=world.register_payload(full_name="Duplicate Record", cnic="35202-7654321-1"),
    ).json()
    payload = {
        "survivor_id": first["id"],
        "merged_id": second["id"],
        "reason": "Confirmed duplicate",
    }
    world.as_permissions(frozenset({"patient:merge"}))
    denied = world.client.post("/api/v1/patients/merge", json=payload)
    assert denied.status_code == 403
    world.as_permissions(ALL_PATIENT_PERMS)
    response = world.client.post("/api/v1/patients/merge", json=payload)
    assert response.status_code == 200
    assert response.json()["version"] == 2
    merged_mrn = second["mrn"]
    assert world.identifiers.resolve(HOSPITAL, merged_mrn) == UUID(first["id"])


def test_duplicate_check_reports_matches(world: ApiWorld) -> None:
    created = world.client.post("/api/v1/patients/", json=world.register_payload()).json()
    other = make_patient(full_name="Synthetic Adult", sequence=9)
    world.patients.add(other)
    world.patients.hashes[other.id] = search_hash(CNIC.normalize(CNIC_A).value)
    world.as_permissions(frozenset({"patient:read"}))
    response = world.client.get(f"/api/v1/patients/{created['id']}/duplicates")
    assert response.status_code == 200
    body = response.json()
    assert body["can_register"] is False
    assert body["matches"] and all(m["id"] != created["id"] for m in body["matches"])


def test_record_deceased_endpoint_and_blocks_repeat(world: ApiWorld) -> None:
    created = world.client.post("/api/v1/patients/", json=world.register_payload()).json()
    response = world.client.post(
        f"/api/v1/patients/{created['id']}/deceased",
        json={"source": "civil registry", "deceased_at": "2026-06-01T12:00:00Z"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "DECEASED"
    assert body["version"] == 2
    assert body["deceased_source"] == "civil registry"
    assert body["deceased_at"].startswith("2026-06-01")
    repeat = world.client.post(
        f"/api/v1/patients/{created['id']}/deceased", json={"source": "again"}
    )
    assert repeat.status_code == 422
    assert repeat.json()["code"] == "VALIDATION_ERROR"


def test_timeline_endpoint_returns_scoped_entries(world: ApiWorld) -> None:
    created = world.client.post("/api/v1/patients/", json=world.register_payload()).json()
    # The timeline is derived from the append-only audit trail, so an audited
    # change must show up as a real entry rather than an empty shaped response.
    changed = world.client.patch(
        f"/api/v1/patients/{created['id']}",
        json={
            "full_name": "Synthetic Corrected",
            "version": 1,
            "reason": "Spelling correction",
        },
    )
    assert changed.status_code == 200
    response = world.client.get(f"/api/v1/patients/{created['id']}/timeline")
    assert response.status_code == 200
    body = response.json()
    assert body["patient_id"] == created["id"]
    actions = [entry["action"] for entry in body["entries"]]
    assert "patient:register" in actions
    assert "patient:demographics_update" in actions
    assert all(entry["entity_id"] == created["id"] for entry in body["entries"])
    # PHI never enters the audit-derived timeline.
    assert CNIC_A not in response.text
    assert "Synthetic Corrected" not in response.text


def test_cross_branch_patient_is_404_for_read_and_write(world: ApiWorld) -> None:
    """QA checklist: a user from another branch cannot read or write the object."""
    foreign = make_patient(branch_id=OTHER_BRANCH, full_name="Synthetic Foreign Branch")
    world.patients.add(foreign)
    assert world.client.get(f"/api/v1/patients/{foreign.id}").status_code == 404
    assert (
        world.client.patch(
            f"/api/v1/patients/{foreign.id}",
            json={"full_name": "Hijack", "version": 1, "reason": "x"},
        ).status_code
        == 404
    )
    assert (
        world.client.post(
            f"/api/v1/patients/{foreign.id}/deceased", json={"source": "x"}
        ).status_code
        == 404
    )
    assert world.client.get(f"/api/v1/patients/{foreign.id}/timeline").status_code == 404
    search = world.client.get("/api/v1/patients/search", params={"q": "Foreign Branch"})
    assert search.status_code == 200 and search.json()["items"] == []


def test_unauthenticated_patient_endpoints_return_401() -> None:
    """Every patient endpoint rejects a request with no bearer token."""
    client = TestClient(create_app())
    cases = [
        ("get", "/api/v1/patients/search", {"params": {"q": "Synthetic"}}),
        ("post", "/api/v1/patients/", {"json": {}}),
        ("get", f"/api/v1/patients/{uuid4()}", {}),
        ("get", f"/api/v1/patients/{uuid4()}/timeline", {}),
    ]
    for method, url, kwargs in cases:
        response = getattr(client, method)(url, **kwargs)
        assert response.status_code == 401, (method, url, response.status_code)
