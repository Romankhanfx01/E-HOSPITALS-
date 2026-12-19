"""Step definitions for the Patient features (REC-001..REC-008).

Runs against in-memory repositories; PostgreSQL-specific SQL is covered in
``tests/integration/test_patient_postgres.py``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from pytest_bdd import given, then, when

from ehospital.modules.patient.application.commands import (
    PatientMergeCommand,
    RecordConsentCommand,
    RecordDeceasedCommand,
    RegisterPatientCommand,
    UpdatePatientCommand,
)
from ehospital.modules.patient.application.errors import ConflictError
from ehospital.modules.patient.application.services.access_service import PatientAccessService
from ehospital.modules.patient.application.services.consent_service import ConsentService
from ehospital.modules.patient.application.services.patient_service import PatientService
from ehospital.modules.patient.domain.value_objects import MRN, ConsentFlags, PatientStatus
from ehospital.shared.time import business_date
from org_fakes import MemoryAuditWriter
from patient_fakes import (
    BRANCH,
    HOSPITAL,
    MemoryAuditDerivedTimelineRepository,
    MemoryBranchDirectory,
    MemoryBreakGlassRepository,
    MemoryCareRelationshipRepository,
    MemoryConsentRepository,
    MemoryMrnSequenceRepository,
    MemoryOutboxRepository,
    MemoryPatientIdentifierRepository,
    MemoryPatientRepository,
    make_actor,
)


class PatientWorld:
    def __init__(self) -> None:
        self.audit = MemoryAuditWriter()
        self.patients = MemoryPatientRepository()
        self.sequences = MemoryMrnSequenceRepository()
        self.identifiers = MemoryPatientIdentifierRepository(self.patients)
        self.consents = MemoryConsentRepository()
        self.care = MemoryCareRelationshipRepository()
        self.break_glass = MemoryBreakGlassRepository()
        self.outbox = MemoryOutboxRepository()
        self.timeline = MemoryAuditDerivedTimelineRepository(self.audit)
        self.branches = MemoryBranchDirectory(active=frozenset({(HOSPITAL, BRANCH)}))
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
        self.access_service = PatientAccessService(
            patient_repo=self.patients,
            care_repo=self.care,
            break_glass_repo=self.break_glass,
            audit_writer=self.audit,
        )
        self.actor = make_actor()
        self.patient = None
        self.mrn = None
        self.other = None
        self.records: dict[str, str] = {}
        self.error: Exception | None = None
        self.timeline_entries: list = []


@pytest.fixture
def world() -> PatientWorld:
    return PatientWorld()


@given("no existing patient matches the identity")
def _no_match(world: PatientWorld) -> None:
    assert world.patients.list_by_hospital(HOSPITAL) == []


@when("the receptionist saves the registration")
def _save_registration(world: PatientWorld) -> None:
    world.patient = world.service.register(
        RegisterPatientCommand(
            branch_id=BRANCH,
            full_name="Synthetic New Patient",
            gender="F",
            date_of_birth=date(1994, 1, 15),
            cnic="35202-1234567-9",
            mobile="03001234567",
        ),
        world.actor,
    )
    world.mrn = world.patient.mrn.value


@then("a unique MRN is generated")
def _unique_mrn(world: PatientWorld) -> None:
    assert world.mrn is not None
    # MRN.parse validates the CODE-YYYY-NNNNNN shape and the check digit.
    assert MRN.parse(world.mrn).value == world.mrn
    assert world.patient.mrn.value == world.mrn
    assert len({p.mrn.value for p in world.patients.patients.values()}) == 1


@then("the MRN cannot be reused")
def _mrn_not_reused(world: PatientWorld) -> None:
    second = world.service.register(
        RegisterPatientCommand(
            branch_id=BRANCH,
            full_name="Synthetic Another Patient",
            gender="M",
            date_of_birth=date(1988, 5, 2),
            cnic="35202-7654321-1",
        ),
        world.actor,
    )
    assert second.mrn.value != world.mrn


@given("several patients with similar names")
def _similar_names(world: PatientWorld) -> None:
    for index, name in enumerate(
        ("Synthetic Similar One", "Synthetic Similar Two", "Synthetic Similar Three")
    ):
        created = world.service.register(
            RegisterPatientCommand(
                branch_id=BRANCH,
                full_name=name,
                gender="F",
                date_of_birth=date(1990 + index, 1, 1),
                father_name=f"Synthetic Father {index}",
                mobile=f"0300123400{index}",
            ),
            world.actor,
        )
    world.other = created


@when("reception searches by name")
def _search_by_name(world: PatientWorld) -> None:
    world.records["results"] = [
        r for r in world.service.search(world.actor, "Synthetic Similar", 10, 0)
    ]


@then("results show name, age, gender, father name and masked mobile digits")
def _minimum_identifiers(world: PatientWorld) -> None:
    rows = world.records["results"]
    assert len(rows) == 3
    for row in rows:
        assert row.full_name and row.father_name
        assert row.gender in {"M", "F", "U"}
        assert row.display_age()
        assert row.mobile_last4 in {"4000", "4001", "4002"}
        assert not hasattr(row, "cnic_full")


@given("an existing patient record")
def _existing_patient(world: PatientWorld) -> None:
    world.patient = world.service.register(
        RegisterPatientCommand(
            branch_id=BRANCH,
            full_name="Synthetic Existing",
            gender="F",
            date_of_birth=date(1992, 3, 4),
            cnic="35202-1234567-9",
        ),
        world.actor,
    )


@when("an authorized user changes the demographics")
def _change_demographics(world: PatientWorld) -> None:
    world.patient = world.service.update(
        UpdatePatientCommand(
            patient_id=world.patient.id,
            full_name="Synthetic Corrected",
            city="Karachi",
            version=world.patient.version,
            reason="Spelling correction",
        ),
        world.actor,
    )


@then("an audit event records old and new values")
def _audit_old_and_new(world: PatientWorld) -> None:
    event = world.audit.events[-1]
    assert event.action == "patient:demographics_update"
    assert event.before == {"version": 1}
    assert event.after is not None and event.after["version"] == 2
    assert "full_name" in event.after["changed_fields"]
    assert event.reason == "Spelling correction"


@then("identity-critical fields remain restricted")
def _identity_restricted(world: PatientWorld) -> None:
    event = world.audit.events[-1]
    serialized = repr((event.before, event.after))
    assert "35202-1234567-9" not in serialized
    assert "Synthetic Corrected" not in serialized
    assert "Karachi" not in serialized


@given("an emergency patient whose identity is unknown")
def _unknown_emergency(world: PatientWorld) -> None:
    world.patient = None


@when("reception creates a temporary record with estimated age and gender")
def _create_temporary(world: PatientWorld) -> None:
    from ehospital.modules.patient.application.commands import CreateTemporaryPatientCommand

    world.patient = world.service.create_temporary(
        CreateTemporaryPatientCommand(
            branch_id=BRANCH,
            estimated_age=40,
            gender="M",
            distinguishing_notes="Unidentified male, synthetic notes, blue jacket",
        ),
        world.actor,
    )


@then("the record is usable for clinical and billing events")
def _usable(world: PatientWorld) -> None:
    assert world.patient.id is not None
    assert world.patient.status is PatientStatus.TEMPORARY
    fetched = world.service.get(world.actor, world.patient.id)
    assert fetched.id == world.patient.id


@then("it carries a temporary identifier and distinguishing notes")
def _temporary_marker(world: PatientWorld) -> None:
    assert world.patient.is_temporary is True
    assert world.patient.mrn.value
    assert world.patient.temporary_notes and "blue jacket" in world.patient.temporary_notes


@given("a temporary patient with consultations and charges")
def _temporary_with_records(world: PatientWorld) -> None:
    from ehospital.modules.patient.application.commands import CreateTemporaryPatientCommand

    world.patient = world.service.create_temporary(
        CreateTemporaryPatientCommand(
            branch_id=BRANCH,
            estimated_age=35,
            gender="F",
            distinguishing_notes="Unidentified, synthetic records",
        ),
        world.actor,
    )
    world.records["consultation"] = world.patient.id.hex
    world.records["charge"] = world.patient.id.hex
    world.records["temporary_mrn"] = world.patient.mrn.value


@when("identity is established and the record is merged under REC-004")
def _merge_temporary(world: PatientWorld) -> None:
    survivor = world.service.register(
        RegisterPatientCommand(
            branch_id=BRANCH,
            full_name="Synthetic Identified Patient",
            gender="F",
            date_of_birth=date(1991, 7, 8),
            cnic="35202-1111111-1",
        ),
        world.actor,
    )
    world.other = world.service.merge(
        PatientMergeCommand(
            survivor_id=survivor.id,
            merged_id=world.patient.id,
            reason="Identity established from CNIC",
        ),
        world.actor,
    )


@then("all clinical and billing records remain linked to the surviving MRN")
def _records_linked(world: PatientWorld) -> None:
    survivor = world.other
    temporary_mrn = world.records["temporary_mrn"]
    resolved = world.identifiers.resolve(HOSPITAL, temporary_mrn)
    assert resolved == survivor.id
    assert world.patients.get(world.patient.id).status is PatientStatus.MERGED
    # Records keyed by patient id resolve through the alias to the surviving MRN.
    assert survivor.mrn.value and world.patients.get(survivor.id).status is PatientStatus.ACTIVE
    assert world.records["consultation"] == world.patient.id.hex
    assert world.records["charge"] == world.patient.id.hex
    assert len(world.identifiers.aliases) == 1
    assert world.identifiers.aliases[0][0] == survivor.id


# --------------------------------------------------------------------------
# duplicate_detection_and_merge.feature (REC-002 / REC-003)
# --------------------------------------------------------------------------


@given("an existing patient with the same CNIC and name")
def _duplicate_existing(world: PatientWorld) -> None:
    world.patient = world.service.register(
        RegisterPatientCommand(
            branch_id=BRANCH,
            full_name="Synthetic Duplicate Source",
            gender="F",
            date_of_birth=date(1990, 1, 1),
            cnic="35202-1234567-9",
        ),
        world.actor,
    )


@when("registration is attempted again")
def _duplicate_retry(world: PatientWorld) -> None:
    try:
        world.service.register(
            RegisterPatientCommand(
                branch_id=BRANCH,
                full_name="Synthetic Duplicate Source",
                gender="F",
                date_of_birth=date(1990, 1, 1),
                cnic="35202-1234567-9",
            ),
            world.actor,
        )
    except ConflictError as exc:
        world.error = exc


@given("an existing active MRN for a CNIC")
def _duplicate_mrn(world: PatientWorld) -> None:
    _duplicate_existing(world)


@when("a second registration uses that CNIC")
def _duplicate_second(world: PatientWorld) -> None:
    _duplicate_retry(world)


@then("a probable-duplicate conflict is raised")
@then("the request is rejected with a duplicate conflict")
def _duplicate_conflict(world: PatientWorld) -> None:
    assert isinstance(world.error, ConflictError), world.error


@then("no second active MRN is created")
def _no_second_mrn(world: PatientWorld) -> None:
    active = [p for p in world.patients.patients.values() if p.status is PatientStatus.ACTIVE]
    assert len(active) == 1


@given("two patient records identified as duplicates")
def _merge_pair(world: PatientWorld) -> None:
    world.patient = world.service.register(
        RegisterPatientCommand(
            branch_id=BRANCH,
            full_name="Synthetic Merged Patient",
            gender="F",
            date_of_birth=date(1989, 2, 3),
            cnic="35202-2222222-2",
        ),
        world.actor,
    )
    world.other = world.service.register(
        RegisterPatientCommand(
            branch_id=BRANCH,
            full_name="Synthetic Survivor Patient",
            gender="F",
            date_of_birth=date(1989, 2, 3),
            cnic="35202-3333333-3",
        ),
        world.actor,
    )
    world.records["merged_mrn"] = world.patient.mrn.value


@when("an authorized merge is approved")
def _merge_approved(world: PatientWorld) -> None:
    # The actor holds both patient:merge and organization:manage (dual permission).
    world.other = world.service.merge(
        PatientMergeCommand(
            survivor_id=world.other.id,
            merged_id=world.patient.id,
            reason="Synthetic duplicate confirmed",
        ),
        world.actor,
    )


@then("the surviving MRN keeps the full history")
def _survivor_history(world: PatientWorld) -> None:
    assert world.other.status is PatientStatus.ACTIVE
    assert world.other.version >= 2
    assert world.patients.get(world.patient.id).status is PatientStatus.MERGED


@then("the merged MRN redirects and remains searchable")
def _merged_alias(world: PatientWorld) -> None:
    assert world.identifiers.resolve(HOSPITAL, world.records["merged_mrn"]) == world.other.id


@then("the merge is audited")
def _merge_audited(world: PatientWorld) -> None:
    assert any(event.action == "patient:merge" for event in world.audit.events)


# --------------------------------------------------------------------------
# guardian_and_consent.feature (REC-006 / REC-008)
# --------------------------------------------------------------------------


@given("a patient whose estimated age indicates a minor")
def _minor_setup(world: PatientWorld) -> None:
    world.error = None


@when("registration is saved without guardian details")
def _minor_register(world: PatientWorld) -> None:
    try:
        world.service.register(
            RegisterPatientCommand(
                branch_id=BRANCH,
                full_name="Synthetic Minor Without Guardian",
                gender="F",
                date_of_birth=date(2018, 1, 1),  # a minor in 2026
            ),
            world.actor,
        )
    except ValueError as exc:
        world.error = exc


@then("the save is rejected with a field-level reason")
def _minor_rejected(world: PatientWorld) -> None:
    assert isinstance(world.error, ValueError)
    assert "guardian" in str(world.error).lower()


@when("treatment, SMS/WhatsApp and data-sharing consents are recorded")
def _consent_recorded(world: PatientWorld) -> None:
    world.consent = world.consent_service.record(
        RecordConsentCommand(
            patient_id=world.patient.id,
            flags=ConsentFlags(
                treatment=True,
                sms=True,
                whatsapp=False,
                data_sharing=True,
            ),
            reason="Synthetic consent capture",
        ),
        world.actor,
    )


@then("each flag stores its value, date and capturing user")
def _consent_flags(world: PatientWorld) -> None:
    consent = world.consent
    assert consent.flags.treatment is True
    assert consent.flags.sms is True
    assert consent.flags.whatsapp is False
    assert consent.flags.data_sharing is True
    assert consent.recorded_on == business_date()
    assert consent.captured_by == world.actor.user_id


@then("later changes are audit-logged")
def _consent_audited(world: PatientWorld) -> None:
    assert any(event.action == "patient:consent" for event in world.audit.events)


# --------------------------------------------------------------------------
# deceased_status.feature (REC-007)
# --------------------------------------------------------------------------


@when("death is recorded with date and source")
def _deceased_recorded(world: PatientWorld) -> None:
    world.patient = world.service.record_deceased(
        RecordDeceasedCommand(
            patient_id=world.patient.id,
            source="Synthetic death certificate",
            deceased_at=datetime.now(UTC),
        ),
        world.actor,
    )


@then("the patient is marked deceased")
def _deceased_status(world: PatientWorld) -> None:
    assert world.patient.status is PatientStatus.DECEASED
    assert world.patient.deceased_at is not None
    assert world.patient.deceased_source == "Synthetic death certificate"


@then("new appointments or orders are blocked by the domain guard")
def _deceased_guard(world: PatientWorld) -> None:
    with pytest.raises(ValueError, match="Deceased patients cannot receive new"):
        world.patient.ensure_accepts_new_care()


@then("a versioned PHI-free event is queued")
def _deceased_event(world: PatientWorld) -> None:
    event = world.outbox.events[-1]
    assert event.event_type == "patient.deceased"
    assert event.version == 1
    assert "Synthetic Existing" not in str(event.payload)
    assert "35202-1234567-9" not in str(event.payload)


# --------------------------------------------------------------------------
# patient_timeline.feature (REC-008)
# --------------------------------------------------------------------------


@then("the timeline lists the change without PHI")
def _timeline(world: PatientWorld) -> None:
    entries = world.service.list_timeline(world.actor, world.patient.id)
    world.timeline_entries = list(entries)
    assert any(entry.action == "patient:demographics_update" for entry in entries)
    serialized = repr([(e.action, e.reason) for e in entries])
    assert "35202-1234567-9" not in serialized
    assert "Synthetic Corrected" not in serialized
