"""Patient registration, search, demographics and governed merge (REC-001..REC-008)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.patient.application.commands import (
    CreateTemporaryPatientCommand,
    DuplicateCheckCommand,
    PatientMergeCommand,
    RecordDeceasedCommand,
    RegisterPatientCommand,
    UpdatePatientCommand,
)
from ehospital.modules.patient.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.modules.patient.application.services.base import AuditedService
from ehospital.modules.patient.application.services.events import emit_patient_event
from ehospital.modules.patient.domain.patient import Patient
from ehospital.modules.patient.domain.ports import (
    BranchDirectory,
    MrnSequenceRepository,
    PatientIdentifierRepository,
    PatientRepository,
    PatientTimelineRepository,
)
from ehospital.modules.patient.domain.value_objects import (
    CNIC,
    MRN,
    PatientStatus,
    TimelineEntry,
)
from ehospital.shared.audit import AuditWriter
from ehospital.shared.field_crypto import search_hash
from ehospital.shared.outbox import OutboxRepository
from ehospital.shared.time import utc_now

MAX_SEARCH_RESULTS = 100
TEMPORARY_NAME = "Unknown emergency patient"


def _last4(value: str | None) -> str | None:
    if not value:
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    return digits[-4:] if len(digits) >= 4 else None


def _hospital_code(hospital_id: UUID) -> str:
    """TBD-06: the first four hex characters of the tenant UUID are the display code."""
    return str(hospital_id).replace("-", "")[:4].upper()


def _identity_dict(patient: Patient) -> dict[str, object]:
    """Audit only non-PHI fields: names, CNIC and addresses never enter audit logs."""
    return {
        "id": str(patient.id),
        "mrn": patient.mrn.value,
        "status": patient.status.value,
        "version": patient.version,
        "is_temporary": patient.is_temporary,
    }


class PatientService(AuditedService):
    def __init__(
        self,
        *,
        patient_repo: PatientRepository,
        mrn_repo: MrnSequenceRepository,
        identifier_repo: PatientIdentifierRepository,
        audit_writer: AuditWriter | None = None,
        timeline_repo: PatientTimelineRepository | None = None,
        outbox: OutboxRepository | None = None,
        branch_directory: BranchDirectory | None = None,
    ) -> None:
        super().__init__(audit_writer)
        self._patients = patient_repo
        self._mrn = mrn_repo
        self._identifiers = identifier_repo
        self._timeline = timeline_repo
        self._outbox = outbox
        self._branches = branch_directory

    def _validate_branch(self, actor: ActingUser, branch_id: UUID) -> None:
        """A client-supplied branch must be active in the actor's hospital and match."""
        if self._branches is not None and not self._branches.is_active_branch(
            actor.hospital_id, actor.branch_id
        ):
            raise NotFoundError("Actor branch not found")
        if branch_id != actor.branch_id:
            if self._branches is None or not self._branches.is_active_branch(
                actor.hospital_id, branch_id
            ):
                raise NotFoundError("Branch not found")
            raise AuthorizationError("Cannot register a patient for another branch")

    def _owned(self, patient_id: UUID, actor: ActingUser) -> Patient:
        patient = self._patients.get(patient_id)
        if (
            patient is None
            or patient.hospital_id != actor.hospital_id
            or patient.branch_id != actor.branch_id
        ):
            raise NotFoundError("Patient not found")
        return patient

    def _allocate_mrn(self, actor: ActingUser) -> MRN:
        year = utc_now().year
        sequence = self._mrn.next(actor.hospital_id, year)
        return MRN.format(_hospital_code(actor.hospital_id), year, sequence)

    def register(self, cmd: RegisterPatientCommand, actor: ActingUser) -> Patient:
        self.require(actor, "patient:write")
        self._validate_branch(actor, cmd.branch_id)
        cnic = CNIC.normalize(cmd.cnic) if cmd.cnic and cmd.cnic.strip() else None
        if cnic is not None:
            digest = search_hash(cnic.value)
            existing = [
                row
                for row in self._patients.find_by_cnic_hash(actor.hospital_id, digest)
                if row.status is PatientStatus.ACTIVE
            ]
            if existing:
                raise ConflictError("A possible duplicate exists")

        patient = Patient.create(
            hospital_id=actor.hospital_id,
            branch_id=cmd.branch_id,
            mrn=self._allocate_mrn(actor),
            full_name=cmd.full_name,
            father_name=cmd.father_name,
            date_of_birth=cmd.date_of_birth,
            estimated_age=cmd.estimated_age,
            gender=cmd.gender,
            mobile_last4=_last4(cmd.mobile),
            cnic_last4=cnic.masked_last4() if cnic else None,
            city=cmd.city,
            address=cmd.address,
            guardian_name=cmd.guardian_name,
            guardian_cnic_last4=_last4(cmd.guardian_cnic),
            guardian_relation=cmd.guardian_relation,
        )
        if patient.is_minor and not (patient.guardian_name and patient.guardian_cnic_last4):
            raise ValueError("Guardian details are required for a minor patient")
        self._patients.add(patient, cnic=cnic.value if cnic else None)
        self.audit(actor, "patient:register", "patients", patient.id, after=_identity_dict(patient))
        emit_patient_event(self._outbox, actor, "patient.registered", patient)
        return patient

    def create_temporary(self, cmd: CreateTemporaryPatientCommand, actor: ActingUser) -> Patient:
        self.require(actor, "patient:emergency")
        self._validate_branch(actor, cmd.branch_id)
        if not cmd.distinguishing_notes.strip():
            raise ValueError("Distinguishing notes are required for a temporary patient")
        patient = Patient.create(
            hospital_id=actor.hospital_id,
            branch_id=cmd.branch_id,
            mrn=self._allocate_mrn(actor),
            full_name=TEMPORARY_NAME,
            gender=cmd.gender,
            status=PatientStatus.TEMPORARY,
            estimated_age=cmd.estimated_age,
            is_temporary=True,
            temporary_notes=cmd.distinguishing_notes,
        )
        self._patients.add(patient)
        self.audit(
            actor,
            "patient:temporary_register",
            "patients",
            patient.id,
            after=_identity_dict(patient),
        )
        emit_patient_event(self._outbox, actor, "patient.temporary_registered", patient)
        return patient

    def search(self, actor: ActingUser, q: str, limit: int, offset: int) -> Sequence[Patient]:
        self.require(actor, "patient:read")
        query = q.strip()
        if not query:
            return ()
        bounded_limit = min(max(limit, 1), MAX_SEARCH_RESULTS)
        return self._patients.search(
            actor.hospital_id,
            query,
            bounded_limit,
            max(offset, 0),
            branch_id=actor.branch_id,
        )

    def get(self, actor: ActingUser, patient_id: UUID) -> Patient:
        self.require(actor, "patient:read")
        return self._owned(patient_id, actor)

    def update(self, cmd: UpdatePatientCommand, actor: ActingUser) -> Patient:
        self.require(actor, "patient:write")
        patient = self._owned(cmd.patient_id, actor)
        if cmd.version != patient.version:
            raise ConflictError("Patient was modified concurrently; reload and retry")
        if not cmd.reason.strip():
            raise ValueError("A reason is required for a demographic change")

        cnic = CNIC.normalize(cmd.cnic) if cmd.cnic and cmd.cnic.strip() else None
        changed = [
            name
            for name, value in (
                ("full_name", cmd.full_name),
                ("father_name", cmd.father_name),
                ("mobile_last4", _last4(cmd.mobile)),
                ("cnic_last4", cnic.masked_last4() if cnic else None),
                ("city", cmd.city),
                ("address", cmd.address),
                ("guardian_name", cmd.guardian_name),
                ("guardian_relation", cmd.guardian_relation),
            )
            if value is not None
        ]
        updated = patient.with_demographics(
            full_name=cmd.full_name,
            father_name=cmd.father_name,
            mobile_last4=_last4(cmd.mobile),
            cnic_last4=cnic.masked_last4() if cnic else None,
            city=cmd.city,
            address=cmd.address,
            guardian_name=cmd.guardian_name,
            guardian_relation=cmd.guardian_relation,
        )
        self._patients.save(updated, cnic=cnic.value if cnic else None)
        self.audit(
            actor,
            "patient:demographics_update",
            "patients",
            updated.id,
            before={"version": patient.version},
            after={"version": updated.version, "changed_fields": sorted(changed)},
            reason=cmd.reason.strip(),
        )
        emit_patient_event(
            self._outbox,
            actor,
            "patient.demographics_updated",
            updated,
            extra={"changed_fields": sorted(changed)},
        )
        return updated

    def record_deceased(self, cmd: RecordDeceasedCommand, actor: ActingUser) -> Patient:
        """REC-007: record death date and source; further appointments/orders are blocked."""
        self.require(actor, "patient:write")
        patient = self._owned(cmd.patient_id, actor)
        moment = cmd.deceased_at or utc_now()
        if moment.tzinfo is None:
            raise ValueError("Deceased timestamp must be timezone-aware")
        deceased_at = moment.astimezone(UTC)
        updated = patient.mark_deceased(deceased_at=deceased_at, source=cmd.source)
        self._patients.save(updated)
        self.audit(
            actor,
            "patient:deceased",
            "patients",
            updated.id,
            before={"status": patient.status.value, "version": patient.version},
            after={
                "status": updated.status.value,
                "version": updated.version,
                "deceased_at": deceased_at.isoformat(),
                "deceased_source": updated.deceased_source,
            },
            reason=(cmd.reason or cmd.source).strip(),
        )
        emit_patient_event(
            self._outbox,
            actor,
            "patient.deceased",
            updated,
            extra={"deceased_at": deceased_at.isoformat()},
        )
        return updated

    def list_timeline(self, actor: ActingUser, patient_id: UUID) -> Sequence[TimelineEntry]:
        """Chronological patient history from the append-only audit trail."""
        self.require(actor, "patient:read")
        self._owned(patient_id, actor)
        if self._timeline is None:
            return ()
        return self._timeline.list_for_patient(actor.hospital_id, patient_id)

    def check_duplicates(
        self, cmd: DuplicateCheckCommand, actor: ActingUser
    ) -> tuple[Sequence[Patient], bool]:
        self.require(actor, "patient:read")
        patient = self._owned(cmd.patient_id, actor)
        digest = self._patients.cnic_hash_for(patient.id)
        if digest is None:
            return (), True
        matches = [
            row
            for row in self._patients.list_duplicates(
                actor.hospital_id, digest, patient.full_name, branch_id=actor.branch_id
            )
            if row.id != patient.id
        ]
        same_cnic_active = [
            row
            for row in matches
            if row.status is PatientStatus.ACTIVE and self._patients.cnic_hash_for(row.id) == digest
        ]
        can_register = not same_cnic_active or actor.can("patient:merge")
        return matches, can_register

    def merge(self, cmd: PatientMergeCommand, actor: ActingUser) -> Patient:
        self.require(actor, "patient:merge")
        self.require(actor, "organization:manage")  # dual approval: two distinct codes
        if not cmd.reason.strip():
            raise ValueError("A merge reason is required")
        survivor = self._owned(cmd.survivor_id, actor)
        merged = self._owned(cmd.merged_id, actor)
        if survivor.id == merged.id:
            raise ConflictError("A patient cannot be merged into itself")
        if survivor.status is PatientStatus.MERGED or merged.status is PatientStatus.MERGED:
            raise ConflictError("A merged patient cannot be merged again")

        self._identifiers.add_alias(survivor.id, merged.mrn.value, cmd.reason.strip())
        self._patients.save(merged.mark_merged())
        updated_survivor = survivor.bumped()
        self._patients.save(updated_survivor)
        self._patients.record_merge(
            hospital_id=actor.hospital_id,
            survivor_id=survivor.id,
            merged_id=merged.id,
            reason=cmd.reason.strip(),
            approved_by=actor.user_id,
        )
        self.audit(
            actor,
            "patient:merge",
            "patients",
            survivor.id,
            before={"version": survivor.version, "merged_mrn": merged.mrn.value},
            after={"version": updated_survivor.version, "status": survivor.status.value},
            reason=cmd.reason.strip(),
        )
        emit_patient_event(
            self._outbox,
            actor,
            "patient.merged",
            updated_survivor,
            extra={"merged_patient_id": str(merged.id), "merged_mrn": merged.mrn.value},
        )
        return updated_survivor
