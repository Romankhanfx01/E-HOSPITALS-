"""Pure OPD prescription and safety rules (Phase 2.5)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from uuid import UUID, uuid4


class PrescriptionStatus(StrEnum):
    DRAFT = "DRAFT"
    FINALIZED = "FINALIZED"


class InteractionStatus(StrEnum):
    CHECKED = "checked"
    NOT_CHECKED = "not_checked"


@dataclass(frozen=True, slots=True)
class PrescriptionItem:
    id: UUID
    medicine_id: UUID
    active_ingredient: str
    dose: str
    route: str | None
    frequency: str | None
    duration_days: int | None
    prescribed_quantity: str
    instructions: str | None

    @classmethod
    def create(
        cls,
        *,
        medicine_id: UUID,
        active_ingredient: str = "",
        dose: str,
        route: str | None,
        frequency: str | None,
        duration_days: int | None,
        prescribed_quantity: str,
        instructions: str | None,
    ) -> PrescriptionItem:
        if not dose.strip() or not prescribed_quantity.strip():
            raise ValueError("medicine, dose and quantity are required")
        quantity = prescribed_quantity.strip()
        try:
            parsed = Decimal(quantity)
        except InvalidOperation as exc:
            raise ValueError("prescribed_quantity must be a positive number") from exc
        if not parsed.is_finite() or parsed <= 0 or parsed >= Decimal("100000000000"):
            raise ValueError("prescribed_quantity must be a positive number")
        exponent = parsed.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -3:
            raise ValueError("prescribed_quantity supports at most 3 decimal places")
        if duration_days is not None and duration_days <= 0:
            raise ValueError("duration_days must be positive")
        return cls(
            uuid4(),
            medicine_id,
            active_ingredient.strip().lower(),
            dose.strip(),
            route,
            frequency,
            duration_days,
            quantity,
            instructions,
        )


@dataclass(frozen=True, slots=True)
class SafetyResult:
    allergy_conflicts: tuple[str, ...]
    duplicate_therapy: tuple[str, ...]
    interaction_status: InteractionStatus
    interaction_message: str | None = None

    @property
    def blocking_conflicts(self) -> tuple[str, ...]:
        return self.allergy_conflicts + self.duplicate_therapy


@dataclass(frozen=True, slots=True)
class Prescription:
    id: UUID
    hospital_id: UUID
    branch_id: UUID
    consultation_id: UUID
    patient_id: UUID
    prescriber_id: UUID
    valid_from: date
    valid_until: date | None
    items: tuple[PrescriptionItem, ...]
    status: PrescriptionStatus = PrescriptionStatus.DRAFT
    finalized_at: datetime | None = None
    finalized_by: UUID | None = None
    safety: SafetyResult | None = None
    version: int = 1

    @classmethod
    def draft(
        cls,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        consultation_id: UUID,
        patient_id: UUID,
        prescriber_id: UUID,
        valid_from: date,
        valid_until: date | None,
        items: tuple[PrescriptionItem, ...],
    ) -> Prescription:
        if not items:
            raise ValueError("prescription must contain at least one medicine")
        if valid_until is not None and valid_until < valid_from:
            raise ValueError("valid_until cannot precede valid_from")
        return cls(
            uuid4(),
            hospital_id,
            branch_id,
            consultation_id,
            patient_id,
            prescriber_id,
            valid_from,
            valid_until,
            items,
        )

    def finalize(self, *, actor_id: UUID, now: datetime, safety: SafetyResult) -> Prescription:
        if self.status is PrescriptionStatus.FINALIZED:
            raise ValueError("prescription is already finalized")
        if safety.blocking_conflicts:
            details: list[str] = []
            if safety.allergy_conflicts:
                details.append("allergy: " + ", ".join(safety.allergy_conflicts))
            if safety.duplicate_therapy:
                details.append("duplicate therapy: " + ", ".join(safety.duplicate_therapy))
            raise ValueError(
                "prescription safety conflicts must be resolved before finalization ("
                + "; ".join(details)
                + ")"
            )
        if safety.interaction_status is InteractionStatus.NOT_CHECKED:
            # ADR-010: unavailable interaction checking is visible, never a pass.
            return Prescription(
                self.id,
                self.hospital_id,
                self.branch_id,
                self.consultation_id,
                self.patient_id,
                self.prescriber_id,
                self.valid_from,
                self.valid_until,
                self.items,
                PrescriptionStatus.FINALIZED,
                now,
                actor_id,
                safety,
            )
        return Prescription(
            self.id,
            self.hospital_id,
            self.branch_id,
            self.consultation_id,
            self.patient_id,
            self.prescriber_id,
            self.valid_from,
            self.valid_until,
            self.items,
            PrescriptionStatus.FINALIZED,
            now,
            actor_id,
            safety,
        )
