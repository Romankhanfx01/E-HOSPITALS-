from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from .consultation import Addendum, Consultation, Diagnosis, Vital
from .prescription import Prescription


class ConsultationRepository(Protocol):
    def get(self, consultation_id: UUID) -> Consultation | None: ...
    def doctor_for_user(self, user_id: UUID, hospital_id: UUID) -> UUID | None: ...
    def context_is_scoped(
        self, visit_id: UUID, doctor_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> bool: ...
    def visit_patient_accepts_care(
        self, visit_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> bool: ...
    def list_worklist(
        self, hospital_id: UUID, branch_id: UUID, doctor_id: UUID | None = None
    ) -> Sequence[Consultation]: ...
    def add(self, consultation: Consultation) -> None: ...
    def save(self, consultation: Consultation, expected_version: int) -> None: ...
    def add_vital(
        self, vital: Vital, visit_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> None: ...
    def add_diagnosis(self, diagnosis: Diagnosis, hospital_id: UUID, branch_id: UUID) -> None: ...
    def add_addendum(self, addendum: Addendum, hospital_id: UUID, branch_id: UUID) -> None: ...


class PrescriptionRepository(Protocol):
    def add(self, prescription: Prescription) -> None: ...
    def get(self, prescription_id: UUID) -> Prescription | None: ...
    def doctor_for_user(self, user_id: UUID, hospital_id: UUID) -> UUID | None: ...
    def consultation_patient(
        self, consultation_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> UUID | None: ...
    def patient_accepts_care(
        self, patient_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> bool: ...
    def medicine_ingredient(
        self, medicine_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> str | None: ...
    def save_finalized(
        self,
        prescription: Prescription,
        expected_version: int,
        hospital_id: UUID,
        branch_id: UUID,
    ) -> None: ...
    def patient_allergens(
        self, hospital_id: UUID, branch_id: UUID, patient_id: UUID
    ) -> Sequence[str]: ...
    def active_ingredients(
        self, hospital_id: UUID, branch_id: UUID, patient_id: UUID
    ) -> Sequence[str]: ...


class InteractionProvider(Protocol):
    def check(self, active_ingredients: Sequence[str]) -> tuple[str, str | None]: ...


class NullInteractionProvider:
    """ADR-010 adapter used until a licensed interaction database is configured."""

    def check(self, active_ingredients: Sequence[str]) -> tuple[str, str | None]:
        return ("not_checked", "No interaction provider configured")
