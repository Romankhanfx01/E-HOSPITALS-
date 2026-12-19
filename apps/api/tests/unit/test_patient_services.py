"""Application-service tests for Patient rules (REC-001..REC-008, RBAC-003)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from ehospital.modules.patient.application.commands import (
    CreateTemporaryPatientCommand,
    DuplicateCheckCommand,
    PatientMergeCommand,
    RecordConsentCommand,
    RecordDeceasedCommand,
    RegisterPatientCommand,
    UpdatePatientCommand,
)
from ehospital.modules.patient.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.modules.patient.application.services.access_service import PatientAccessService
from ehospital.modules.patient.application.services.consent_service import ConsentService
from ehospital.modules.patient.application.services.patient_service import PatientService
from ehospital.modules.patient.domain.value_objects import (
    CNIC,
    ConsentFlags,
    PatientStatus,
    TimelineEntry,
)
from ehospital.shared.field_crypto import search_hash
from org_fakes import MemoryAuditWriter
from patient_fakes import (
    BRANCH,
    DOCTOR,
    HOSPITAL,
    OTHER_BRANCH,
    OTHER_HOSPITAL,
    USER,
    MemoryBranchDirectory,
    MemoryBreakGlassRepository,
    MemoryCareRelationshipRepository,
    MemoryConsentRepository,
    MemoryMrnSequenceRepository,
    MemoryOutboxRepository,
    MemoryPatientIdentifierRepository,
    MemoryPatientRepository,
    MemoryTimelineRepository,
    make_actor,
    make_patient,
)

ADULT_DOB = date(1990, 1, 1)
MINOR_DOB = date.today() - timedelta(days=1000)
CNIC_A = "35202-1234567-9"
CNIC_B = "35202-7654321-1"


class Services:
    def __init__(self) -> None:
        self.audit = MemoryAuditWriter()
        self.patients = MemoryPatientRepository()
        self.sequences = MemoryMrnSequenceRepository()
        self.identifiers = MemoryPatientIdentifierRepository(self.patients)
        self.consents = MemoryConsentRepository()
        self.care = MemoryCareRelationshipRepository()
        self.breaks = MemoryBreakGlassRepository()
        self.outbox = MemoryOutboxRepository()
        self.timeline = MemoryTimelineRepository(self.patients)
        self.branches = MemoryBranchDirectory(
            active=frozenset({(HOSPITAL, BRANCH), (OTHER_HOSPITAL, OTHER_BRANCH)})
        )
        self.service = PatientService(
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
        self.access = PatientAccessService(
            patient_repo=self.patients,
            care_repo=self.care,
            break_glass_repo=self.breaks,
            audit_writer=self.audit,
        )
        self.actor = make_actor()

    def register(self, **overrides: object) -> object:
        values: dict[str, object] = {
            "branch_id": BRANCH,
            "full_name": "Synthetic Adult",
            "gender": "U",
            "date_of_birth": ADULT_DOB,
            "cnic": CNIC_A,
        }
        values.update(overrides)
        return self.service.register(
            RegisterPatientCommand(**values),  # type: ignore[arg-type]
            self.actor,
        )


@pytest.fixture
def services() -> Services:
    return Services()


def test_register_allocates_unique_mrn_and_audits_non_phi(services: Services) -> None:
    first = services.register()
    second = services.register(full_name="Synthetic Second", cnic=CNIC_B)
    assert first.mrn.value != second.mrn.value
    assert first.status is PatientStatus.ACTIVE
    assert services.audit.events[-1].action == "patient:register"
    assert services.audit.events[-1].after is not None
    assert "full_name" not in services.audit.events[-1].after
    assert "cnic_last4" not in services.audit.events[-1].after


def test_register_rejects_same_cnic_active_duplicate(services: Services) -> None:
    services.register()
    with pytest.raises(ConflictError, match="possible duplicate"):
        services.register(full_name="Synthetic Duplicate", cnic=CNIC_A)


def test_cross_tenant_patient_is_not_found(services: Services) -> None:
    foreign = make_patient(hospital_id=OTHER_HOSPITAL, sequence=9)
    services.patients.add(foreign)
    with pytest.raises(NotFoundError, match="Patient not found"):
        services.service.get(services.actor, foreign.id)
    assert list(services.service.search(services.actor, "Synthetic", 10, 0)) == []


def test_update_audits_version_and_rejects_stale_version(services: Services) -> None:
    patient = services.register()
    updated = services.service.update(
        UpdatePatientCommand(
            patient_id=patient.id,
            full_name="Synthetic Renamed",
            city="Karachi",
            version=1,
            reason="Spelling correction",
        ),
        services.actor,
    )
    assert updated.version == 2 and updated.city == "Karachi"
    event = services.audit.events[-1]
    assert event.action == "patient:demographics_update"
    assert event.reason == "Spelling correction"
    assert event.before == {"version": 1}
    assert event.after is not None and event.after["version"] == 2
    with pytest.raises(ConflictError, match="concurrently"):
        services.service.update(
            UpdatePatientCommand(
                patient_id=patient.id, full_name="Stale", version=1, reason="stale"
            ),
            services.actor,
        )


def test_minor_requires_guardian_before_registration_and_consent(services: Services) -> None:
    with pytest.raises(ValueError, match="Guardian details"):
        services.register(full_name="Minor", date_of_birth=MINOR_DOB, cnic=None)
    minor = services.register(
        full_name="Minor",
        date_of_birth=MINOR_DOB,
        cnic=None,
        guardian_name="Synthetic Guardian",
        guardian_cnic="35202-1111111-1",
        guardian_relation="Parent",
    )
    assert minor.is_minor is True
    unguarded = make_patient(full_name="Unguarded minor", date_of_birth=MINOR_DOB)
    services.patients.add(unguarded)
    with pytest.raises(ValueError, match="Guardian details"):
        services.consent_service.record(
            RecordConsentCommand(patient_id=unguarded.id, flags=ConsentFlags(treatment=True)),
            services.actor,
        )


def test_consent_records_flags_and_is_audited(services: Services) -> None:
    patient = services.register()
    consent = services.consent_service.record(
        RecordConsentCommand(
            patient_id=patient.id,
            flags=ConsentFlags(treatment=True, sms=True, whatsapp=False, data_sharing=False),
        ),
        services.actor,
    )
    assert consent.captured_by == USER
    assert consent.flags.treatment and consent.flags.sms
    listed = services.consent_service.list_for_patient(patient.id, services.actor)
    assert len(listed) == 1
    assert services.audit.events[-1].action == "patient:consent"


def test_merge_reassigns_alias_and_bumps_survivor_version(services: Services) -> None:
    survivor = services.register()
    merged = services.register(full_name="Duplicate Record", cnic=CNIC_B)
    merged_mrn = merged.mrn.value
    result = services.service.merge(
        PatientMergeCommand(
            survivor_id=survivor.id, merged_id=merged.id, reason="Confirmed duplicate"
        ),
        services.actor,
    )
    assert result.version == survivor.version + 1
    assert services.patients.get(merged.id).status is PatientStatus.MERGED
    assert services.identifiers.resolve(HOSPITAL, merged_mrn) == survivor.id
    assert services.audit.events[-1].action == "patient:merge"


def test_alias_resolution_is_tenant_scoped() -> None:
    """An alias from hospital A must never resolve for a hospital B caller."""
    patient = make_patient(hospital_id=HOSPITAL, sequence=1)
    patients = MemoryPatientRepository()
    patients.add(patient)
    identifiers = MemoryPatientIdentifierRepository(patients)
    mrn = patient.mrn.value
    identifiers.add_alias(patient.id, mrn, "Confirmed duplicate")

    assert identifiers.resolve(HOSPITAL, mrn) == patient.id
    assert identifiers.resolve(OTHER_HOSPITAL, mrn) is None


def test_merge_requires_dual_approval(services: Services) -> None:
    survivor = services.register()
    merged = services.register(full_name="Duplicate Record", cnic=CNIC_B)
    services.actor = make_actor(
        permissions=frozenset({"patient:read", "patient:merge", "organization:manage"})
    )
    with pytest.raises(AuthorizationError, match="patient:write"):
        services.register()
    single = make_actor(permissions=frozenset({"patient:merge"}))
    with pytest.raises(AuthorizationError, match="organization:manage"):
        services.service.merge(
            PatientMergeCommand(
                survivor_id=survivor.id, merged_id=merged.id, reason="Confirmed duplicate"
            ),
            single,
        )


def test_break_glass_requires_reason_and_expires(services: Services) -> None:
    patient = services.register()
    doctor = make_actor(
        user_id=DOCTOR,
        permissions=frozenset({"patient:read", "patient:break_glass"}),
        roles=frozenset({"doctor"}),
    )
    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    with pytest.raises(AuthorizationError, match="no valid break-glass reason"):
        services.access.assert_can_view(patient.id, doctor, "  ", now=now)
    services.access.assert_can_view(patient.id, doctor, "Emergency treatment", now=now)
    window = services.access.active_window(patient.id, doctor, now=now)
    assert window is not None and window.window_minutes == 30
    assert window.expires_at == now + timedelta(minutes=30)
    assert services.audit.events[-1].action == "break_glass:access"
    assert (
        services.access.active_window(patient.id, doctor, now=now + timedelta(minutes=31)) is None
    )


def test_care_relationship_allows_view_without_reason(services: Services) -> None:
    patient = services.register()
    doctor = make_actor(
        user_id=DOCTOR,
        permissions=frozenset({"patient:read"}),
        roles=frozenset({"doctor"}),
    )
    services.care.add(HOSPITAL, patient.id, DOCTOR)
    services.access.assert_can_view(patient.id, doctor, "", now=datetime.now(UTC))
    assert services.breaks.events == []


def test_duplicate_check_blocks_unless_merge_permitted(services: Services) -> None:
    first = services.register()
    services.register(full_name="Duplicate Record", cnic=CNIC_B)
    reader = make_actor(permissions=frozenset({"patient:read"}))
    matches, can_register = services.service.check_duplicates(
        DuplicateCheckCommand(patient_id=first.id), reader
    )
    assert matches == []
    assert can_register is True

    same = make_patient(full_name="Same identity", cnic=CNIC_A, sequence=77)
    services.patients.add(same)
    services.patients.hashes[same.id] = search_hash(CNIC.normalize(CNIC_A).value)
    matches, can_register = services.service.check_duplicates(
        DuplicateCheckCommand(patient_id=first.id), reader
    )
    assert any(row.id == same.id for row in matches)
    assert can_register is False
    approver = make_actor(permissions=frozenset({"patient:read", "patient:merge"}))
    _, can_register = services.service.check_duplicates(
        DuplicateCheckCommand(patient_id=first.id), approver
    )
    assert can_register is True


def test_temporary_patient_needs_emergency_permission(services: Services) -> None:
    with pytest.raises(AuthorizationError, match="patient:emergency"):
        services.service.create_temporary(
            CreateTemporaryPatientCommand(BRANCH, 40, "U", "Distinguishing notes"),
            make_actor(permissions=frozenset({"patient:write"})),
        )
    patient = services.service.create_temporary(
        CreateTemporaryPatientCommand(BRANCH, 40, "U", "Distinguishing notes"),
        services.actor,
    )
    assert patient.is_temporary and patient.status is PatientStatus.TEMPORARY
    assert services.audit.events[-1].action == "patient:temporary_register"


def test_cross_branch_patient_is_never_visible_or_writable(services: Services) -> None:
    """A patient in another branch of the same hospital is treated as absent."""
    foreign = make_patient(branch_id=OTHER_BRANCH, full_name="Synthetic Other Branch")
    services.patients.add(foreign)

    with pytest.raises(NotFoundError, match="Patient not found"):
        services.service.get(services.actor, foreign.id)
    with pytest.raises(NotFoundError, match="Patient not found"):
        services.service.update(
            UpdatePatientCommand(patient_id=foreign.id, full_name="Hijack", version=1, reason="x"),
            services.actor,
        )
    with pytest.raises(NotFoundError, match="Patient not found"):
        services.service.record_deceased(
            RecordDeceasedCommand(patient_id=foreign.id, source="external"), services.actor
        )
    with pytest.raises(NotFoundError, match="Patient not found"):
        services.consent_service.record(
            RecordConsentCommand(patient_id=foreign.id, flags=ConsentFlags(treatment=True)),
            services.actor,
        )
    assert list(services.service.search(services.actor, "Other Branch", 50, 0)) == []
    with pytest.raises(NotFoundError, match="Patient not found"):
        services.service.list_timeline(services.actor, foreign.id)
    assert services.patients.merges == []


def test_register_rejects_forged_other_branch(services: Services) -> None:
    with pytest.raises((NotFoundError, AuthorizationError)):
        services.register(branch_id=OTHER_BRANCH)
    assert services.patients.patients == {}


def test_record_deceased_blocks_new_care_and_is_audited(services: Services) -> None:
    patient = services.register()
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    updated = services.service.record_deceased(
        RecordDeceasedCommand(patient_id=patient.id, source="civil registry", deceased_at=moment),
        services.actor,
    )
    assert updated.status is PatientStatus.DECEASED
    assert updated.deceased_at == moment
    assert updated.deceased_source == "civil registry"
    with pytest.raises(ValueError, match="Deceased patients cannot receive new"):
        updated.ensure_accepts_new_care()
    with pytest.raises(ValueError, match="already recorded as deceased"):
        services.service.record_deceased(
            RecordDeceasedCommand(patient_id=patient.id, source="again"), services.actor
        )
    assert services.audit.events[-1].action == "patient:deceased"
    after = services.audit.events[-1].after or {}
    assert after.get("deceased_source") == "civil registry"
    assert "full_name" not in after


def test_outbox_events_are_versioned_and_phi_free(services: Services) -> None:
    patient = services.register(cnic=CNIC_A)
    services.service.record_deceased(
        RecordDeceasedCommand(patient_id=patient.id, source="civil registry"), services.actor
    )
    events = services.outbox.events
    assert [event.event_type for event in events] == [
        "patient.registered",
        "patient.deceased",
    ]
    assert all(event.version == 1 for event in events)
    assert all(event.aggregate_type == "patient" for event in events)
    for event in events:
        assert "full_name" not in event.payload
        assert "cnic" not in event.payload
        assert "address" not in event.payload
        assert event.payload["patient_id"] == str(patient.id)


def test_timeline_is_scoped_to_patient_and_hospital(services: Services) -> None:
    patient = services.register()
    other = services.register(full_name="Synthetic Other", cnic=CNIC_B)
    services.timeline.add(
        patient.id,
        TimelineEntry(
            occurred_at=datetime.now(UTC),
            action="patient:register",
            actor_user_id=services.actor.user_id,
            entity_type="patients",
            entity_id=patient.id,
        ),
    )
    entries = services.service.list_timeline(services.actor, patient.id)
    assert len(entries) == 1 and entries[0].action == "patient:register"
    assert list(services.service.list_timeline(services.actor, other.id)) == []
