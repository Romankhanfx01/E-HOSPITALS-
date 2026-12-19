"""Repository ports for the Patient module (implemented in infrastructure)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from ehospital.modules.patient.domain.patient import Patient
from ehospital.modules.patient.domain.value_objects import (
    BreakGlassEvent,
    Consent,
    TimelineEntry,
)


class PatientRepository(ABC):
    @abstractmethod
    def add(self, patient: Patient, *, cnic: str | None = None) -> None:
        """Insert a patient; the raw CNIC is encrypted, never stored in clear text."""
        ...

    @abstractmethod
    def get(self, patient_id: UUID) -> Patient | None: ...

    @abstractmethod
    def get_by_mrn(self, hospital_id: UUID, mrn: str) -> Patient | None: ...

    @abstractmethod
    def find_by_cnic_hash(self, hospital_id: UUID, cnic_hash: bytes) -> Sequence[Patient]: ...

    @abstractmethod
    def cnic_hash_for(self, patient_id: UUID) -> bytes | None: ...

    @abstractmethod
    def search(
        self,
        hospital_id: UUID,
        q: str,
        limit: int,
        offset: int,
        branch_id: UUID | None = None,
    ) -> Sequence[Patient]: ...

    @abstractmethod
    def list_duplicates(
        self,
        hospital_id: UUID,
        cnic_hash: bytes,
        name: str,
        branch_id: UUID | None = None,
    ) -> Sequence[Patient]: ...

    @abstractmethod
    def save(self, patient: Patient, *, cnic: str | None = None) -> None:
        """Persist the next version; the caller has already bumped ``version``."""
        ...

    @abstractmethod
    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Patient]: ...

    @abstractmethod
    def record_merge(
        self,
        *,
        hospital_id: UUID,
        survivor_id: UUID,
        merged_id: UUID,
        reason: str,
        approved_by: UUID,
    ) -> None:
        """Append the merge-ledger row (baseline ``patient_merges``)."""
        ...


class PatientTimelineRepository(ABC):
    @abstractmethod
    def list_for_patient(self, hospital_id: UUID, patient_id: UUID) -> Sequence[TimelineEntry]:
        """Return chronological patient events; never exposes PHI payloads."""
        ...


class BranchDirectory(ABC):
    """Read-only check that a branch belongs to the actor's hospital."""

    @abstractmethod
    def is_active_branch(self, hospital_id: UUID, branch_id: UUID) -> bool: ...


class MrnSequenceRepository(ABC):
    @abstractmethod
    def next(self, hospital_id: UUID, year: int) -> int:
        """Atomically allocate the next per-hospital, per-year sequence."""
        ...


class PatientIdentifierRepository(ABC):
    @abstractmethod
    def add_alias(self, patient_id: UUID, mrn: str, reason: str | None) -> None: ...

    @abstractmethod
    def resolve(self, hospital_id: UUID, mrn: str) -> UUID | None:
        """Resolve a current or merged MRN to the owning patient within a tenant."""
        ...


class ConsentRepository(ABC):
    @abstractmethod
    def add(self, consent: Consent) -> None: ...

    @abstractmethod
    def list_for_patient(self, patient_id: UUID) -> Sequence[Consent]: ...


class CareRelationshipRepository(ABC):
    @abstractmethod
    def has(self, patient_id: UUID, doctor_user_id: UUID) -> bool: ...

    @abstractmethod
    def add(
        self,
        hospital_id: UUID,
        patient_id: UUID,
        doctor_user_id: UUID,
        relationship_type: str = "ASSIGNED",
    ) -> None: ...


class BreakGlassRepository(ABC):
    @abstractmethod
    def add(self, event: BreakGlassEvent) -> None: ...

    @abstractmethod
    def active(self, patient_id: UUID, actor_id: UUID, now: datetime) -> BreakGlassEvent | None: ...
