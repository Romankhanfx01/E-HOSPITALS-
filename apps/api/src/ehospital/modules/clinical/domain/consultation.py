"""Consultation aggregate and immutable clinical facts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4


class ConsultationStatus(StrEnum):
    DRAFT = "DRAFT"
    FINAL = "FINAL"


@dataclass(frozen=True)
class Vital:
    id: UUID
    consultation_id: UUID
    vital_type: str
    value_numeric: float | None
    value_text: str | None
    unit: str | None
    measured_at: datetime
    measured_by: UUID


@dataclass(frozen=True)
class Diagnosis:
    id: UUID
    consultation_id: UUID
    code: str
    description: str
    is_primary: bool


@dataclass(frozen=True)
class Addendum:
    id: UUID
    consultation_id: UUID
    author_id: UUID
    reason: str
    text: str
    created_at: datetime


@dataclass(frozen=True)
class Consultation:
    id: UUID
    hospital_id: UUID
    branch_id: UUID
    visit_id: UUID
    doctor_id: UUID
    note_text: str | None = None
    assessment: str | None = None
    plan: str | None = None
    status: ConsultationStatus = ConsultationStatus.DRAFT
    finalized_at: datetime | None = None
    version: int = 1

    @classmethod
    def start(
        cls, hospital_id: UUID, branch_id: UUID, visit_id: UUID, doctor_id: UUID
    ) -> Consultation:
        return cls(uuid4(), hospital_id, branch_id, visit_id, doctor_id)

    def update_draft(
        self,
        *,
        note_text: str | None,
        assessment: str | None,
        plan: str | None,
    ) -> Consultation:
        if self.status is ConsultationStatus.FINAL:
            raise ValueError("finalized consultation is immutable")
        note = (note_text or "").strip() or None
        assess = (assessment or "").strip() or None
        plan_text = (plan or "").strip() or None
        if not note and not assess and not plan_text:
            raise ValueError("consultation content is required")
        for label, value in (("note_text", note), ("assessment", assess), ("plan", plan_text)):
            if value is not None and len(value) > 20000:
                raise ValueError(f"{label} is at most 20000 characters")
        return Consultation(
            self.id,
            self.hospital_id,
            self.branch_id,
            self.visit_id,
            self.doctor_id,
            note,
            assess,
            plan_text,
            self.status,
            self.finalized_at,
            self.version + 1,
        )

    def finalize(self) -> Consultation:
        if self.status is ConsultationStatus.FINAL:
            raise ValueError("consultation is already finalized")
        if (
            not any((self.note_text or "").strip() for _ in [0])
            and not (self.assessment or "").strip()
            and not (self.plan or "").strip()
        ):
            raise ValueError("consultation content is required")
        return Consultation(
            self.id,
            self.hospital_id,
            self.branch_id,
            self.visit_id,
            self.doctor_id,
            self.note_text,
            self.assessment,
            self.plan,
            ConsultationStatus.FINAL,
            datetime.now(UTC),
            self.version + 1,
        )
