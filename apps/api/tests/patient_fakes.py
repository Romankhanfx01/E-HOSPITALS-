"""In-memory Patient repositories shared by unit, API and BDD tests (synthetic data only)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.patient.domain.patient import Patient
from ehospital.modules.patient.domain.ports import (
    BranchDirectory,
    BreakGlassRepository,
    CareRelationshipRepository,
    ConsentRepository,
    MrnSequenceRepository,
    PatientIdentifierRepository,
    PatientRepository,
    PatientTimelineRepository,
)
from ehospital.modules.patient.domain.value_objects import (
    CNIC,
    MRN,
    BreakGlassEvent,
    Consent,
    PatientStatus,
    TimelineEntry,
)
from ehospital.shared.field_crypto import search_hash
from ehospital.shared.outbox import EventEnvelope, OutboxRepository

HOSPITAL = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_HOSPITAL = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
BRANCH = UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
OTHER_BRANCH = UUID("dddddddd-dddd-dddd-dddd-dddddddddddd")
USER = UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")
DOCTOR = UUID("ffffffff-ffff-ffff-ffff-ffffffffffff")
OTHER_DOCTOR = UUID("11111111-2222-3333-4444-555555555555")

ALL_PATIENT_PERMS = frozenset(
    {
        "patient:read",
        "patient:write",
        "patient:merge",
        "patient:emergency",
        "patient:break_glass",
        "organization:manage",
    }
)


def make_actor(
    *,
    user_id: UUID = USER,
    hospital_id: UUID = HOSPITAL,
    branch_id: UUID = BRANCH,
    permissions: frozenset[str] = ALL_PATIENT_PERMS,
    roles: frozenset[str] = frozenset({"hospital_admin"}),
) -> ActingUser:
    return ActingUser(
        user_id=user_id,
        hospital_id=hospital_id,
        branch_id=branch_id,
        roles=roles,
        permissions=permissions,
        correlation_id=str(uuid4()),
    )


def make_mrn(hospital_id: UUID = HOSPITAL, sequence: int = 1) -> MRN:
    return MRN.format(str(hospital_id).replace("-", "")[:4], 2026, sequence)


def make_patient(
    *,
    patient_id: UUID | None = None,
    hospital_id: UUID = HOSPITAL,
    branch_id: UUID = BRANCH,
    sequence: int = 1,
    full_name: str = "Synthetic Adult",
    cnic: str | None = None,
    status: PatientStatus = PatientStatus.ACTIVE,
    date_of_birth: date | None = None,
    estimated_age: int | None = None,
    is_temporary: bool = False,
    guardian_name: str | None = None,
    guardian_cnic_last4: str | None = None,
) -> Patient:
    return Patient(
        id=patient_id or uuid4(),
        hospital_id=hospital_id,
        branch_id=branch_id,
        mrn=make_mrn(hospital_id, sequence),
        status=status,
        full_name=full_name,
        father_name="Synthetic Father",
        date_of_birth=date_of_birth,
        estimated_age=estimated_age,
        gender="U",
        mobile_last4="4321",
        cnic_last4=CNIC.normalize(cnic).masked_last4() if cnic else None,
        is_temporary=is_temporary,
        temporary_notes=None,
        guardian_name=guardian_name,
        guardian_cnic_last4=guardian_cnic_last4,
        guardian_relation=None,
        version=1,
    )


class MemoryPatientRepository(PatientRepository):
    def __init__(self) -> None:
        self.patients: dict[UUID, Patient] = {}
        self.hashes: dict[UUID, bytes] = {}
        self.merges: list[tuple[UUID, UUID, UUID, str, UUID]] = []

    def add(self, patient: Patient, *, cnic: str | None = None) -> None:
        self.patients[patient.id] = patient
        if cnic:
            self.hashes[patient.id] = search_hash(cnic)

    def get(self, patient_id: UUID) -> Patient | None:
        return self.patients.get(patient_id)

    def get_by_mrn(self, hospital_id: UUID, mrn: str) -> Patient | None:
        return next(
            (
                p
                for p in self.patients.values()
                if p.hospital_id == hospital_id and p.mrn.value == mrn
            ),
            None,
        )

    def find_by_cnic_hash(self, hospital_id: UUID, cnic_hash: bytes) -> Sequence[Patient]:
        return [
            p
            for p in self.patients.values()
            if p.hospital_id == hospital_id and self.hashes.get(p.id) == cnic_hash
        ]

    def cnic_hash_for(self, patient_id: UUID) -> bytes | None:
        return self.hashes.get(patient_id)

    def search(
        self,
        hospital_id: UUID,
        q: str,
        limit: int,
        offset: int,
        branch_id: UUID | None = None,
    ) -> Sequence[Patient]:
        needle = q.lower()
        rows = sorted(
            (
                p
                for p in self.patients.values()
                if p.hospital_id == hospital_id
                and (branch_id is None or p.branch_id == branch_id)
                and (
                    needle in p.full_name.lower()
                    or needle in p.mrn.value.lower()
                    or (p.father_name is not None and needle in p.father_name.lower())
                    or (p.mobile_last4 is not None and needle == p.mobile_last4)
                )
            ),
            key=lambda p: p.full_name,
        )
        return rows[offset : offset + limit]

    def list_duplicates(
        self,
        hospital_id: UUID,
        cnic_hash: bytes,
        name: str,
        branch_id: UUID | None = None,
    ) -> Sequence[Patient]:
        return [
            p
            for p in self.patients.values()
            if p.hospital_id == hospital_id
            and (branch_id is None or p.branch_id == branch_id)
            and (self.hashes.get(p.id) == cnic_hash or name.lower() in p.full_name.lower())
        ]

    def save(self, patient: Patient, *, cnic: str | None = None) -> None:
        self.patients[patient.id] = patient
        if cnic:
            self.hashes[patient.id] = search_hash(cnic)

    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Patient]:
        return [p for p in self.patients.values() if p.hospital_id == hospital_id]

    def record_merge(
        self,
        *,
        hospital_id: UUID,
        survivor_id: UUID,
        merged_id: UUID,
        reason: str,
        approved_by: UUID,
    ) -> None:
        self.merges.append((hospital_id, survivor_id, merged_id, reason, approved_by))


class MemoryMrnSequenceRepository(MrnSequenceRepository):
    def __init__(self) -> None:
        self.sequences: dict[tuple[UUID, int], int] = {}

    def next(self, hospital_id: UUID, year: int) -> int:
        key = (hospital_id, year)
        value = self.sequences.get(key, 0) + 1
        self.sequences[key] = value
        return value


class MemoryPatientIdentifierRepository(PatientIdentifierRepository):
    def __init__(self, patients: MemoryPatientRepository | None = None) -> None:
        # (patient_id, hospital_id, mrn, reason) — mirror the PG repo, which
        # scopes alias lookup by the joined patient's hospital_id.
        self.aliases: list[tuple[UUID, UUID | None, str, str | None]] = []
        self.patients = patients

    def add_alias(self, patient_id: UUID, mrn: str, reason: str | None) -> None:
        patient = self.patients.get(patient_id) if self.patients else None
        self.aliases.append((patient_id, patient.hospital_id if patient else None, mrn, reason))

    def resolve(self, hospital_id: UUID, mrn: str) -> UUID | None:
        alias = next(
            (
                pid
                for pid, alias_hospital, alias_mrn, _ in self.aliases
                if alias_hospital == hospital_id and alias_mrn == mrn
            ),
            None,
        )
        if alias is not None:
            return alias
        current = self.patients.get_by_mrn(hospital_id, mrn) if self.patients else None
        return current.id if current is not None else None


class MemoryConsentRepository(ConsentRepository):
    def __init__(self) -> None:
        self.consents: list[Consent] = []

    def add(self, consent: Consent) -> None:
        self.consents.append(consent)

    def list_for_patient(self, patient_id: UUID) -> Sequence[Consent]:
        return [c for c in self.consents if c.patient_id == patient_id]


class MemoryCareRelationshipRepository(CareRelationshipRepository):
    def __init__(self) -> None:
        self.links: set[tuple[UUID, UUID]] = set()

    def has(self, patient_id: UUID, doctor_user_id: UUID) -> bool:
        return (patient_id, doctor_user_id) in self.links

    def add(
        self,
        hospital_id: UUID,
        patient_id: UUID,
        doctor_user_id: UUID,
        relationship_type: str = "ASSIGNED",
    ) -> None:
        self.links.add((patient_id, doctor_user_id))


class MemoryBreakGlassRepository(BreakGlassRepository):
    def __init__(self) -> None:
        self.events: list[BreakGlassEvent] = []

    def add(self, event: BreakGlassEvent) -> None:
        self.events.append(event)

    def active(self, patient_id: UUID, actor_id: UUID, now: datetime) -> BreakGlassEvent | None:
        candidates = [
            event
            for event in self.events
            if event.patient_id == patient_id
            and event.actor_user_id == actor_id
            and event.is_active(now)
        ]
        return max(candidates, key=lambda e: e.expires_at) if candidates else None


class MemoryOutboxRepository(OutboxRepository):
    def __init__(self) -> None:
        self.events: list[EventEnvelope] = []
        self.processed: set[tuple[UUID, str]] = set()

    def append(self, event: EventEnvelope) -> None:
        self.events.append(event)

    def claim_batch(self, limit: int) -> Sequence[EventEnvelope]:
        return [e for e in self.events if e.event_id not in {p[0] for p in self.processed}][:limit]

    def mark_published(self, event_id: UUID) -> None:
        return None

    def record_processed(self, event_id: UUID, consumer: str) -> bool:
        key = (event_id, consumer)
        if key in self.processed:
            return False
        self.processed.add(key)
        return True

    def release_processed(self, event_id: UUID, consumer: str) -> None:
        self.processed.discard((event_id, consumer))


class MemoryTimelineRepository(PatientTimelineRepository):
    def __init__(self, patients: MemoryPatientRepository | None = None) -> None:
        self.patients = patients
        self.entries: dict[tuple[UUID, UUID], list[TimelineEntry]] = {}

    def add(self, patient_id: UUID, entry: TimelineEntry) -> None:
        patient = self.patients.get(patient_id) if self.patients else None
        # A patient-less entry cannot be scoped; bucket it under the nil UUID
        # so it is never returned to a real hospital caller.
        key = (patient.hospital_id if patient else UUID(int=0), patient_id)
        self.entries.setdefault(key, []).append(entry)

    def list_for_patient(self, hospital_id: UUID, patient_id: UUID) -> Sequence[TimelineEntry]:
        return list(self.entries.get((hospital_id, patient_id), ()))


class MemoryAuditDerivedTimelineRepository(MemoryTimelineRepository):
    """Mirror the PostgreSQL read model: entries come from the audit trail.

    Production builds the patient timeline from append-only ``audit_logs``. This
    fake derives it the same way so API/BDD tests verify that behaviour instead
    of a hand-populated list that could hide a broken integration.
    """

    def __init__(self, audit_writer: Any) -> None:
        super().__init__()
        self._audit = audit_writer

    def list_for_patient(self, hospital_id: UUID, patient_id: UUID) -> Sequence[TimelineEntry]:
        derived: list[TimelineEntry] = []
        for event in self._audit.events:
            if event.hospital_id != hospital_id:
                continue
            if (event.entity_type, event.entity_id) != ("patients", patient_id):
                continue
            derived.append(
                TimelineEntry(
                    occurred_at=datetime.now(UTC),
                    action=event.action,
                    actor_user_id=UUID(event.actor),
                    entity_type=event.entity_type,
                    entity_id=event.entity_id,
                    reason=event.reason,
                    correlation_id=UUID(event.correlation_id),
                )
            )
        return derived


class MemoryBranchDirectory(BranchDirectory):
    def __init__(self, active: frozenset[tuple[UUID, UUID]] = frozenset()) -> None:
        self.active = active

    def is_active_branch(self, hospital_id: UUID, branch_id: UUID) -> bool:
        return (hospital_id, branch_id) in self.active
