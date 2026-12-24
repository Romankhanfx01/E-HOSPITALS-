from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..domain.prescription import Prescription


class PrescriptionItemRequest(BaseModel):
    medicine_id: UUID
    dose: str = Field(min_length=1, max_length=100)
    route: str | None = None
    frequency: str | None = None
    duration_days: int | None = Field(default=None, gt=0)
    prescribed_quantity: str = Field(min_length=1)
    instructions: str | None = None


class PrescriptionCreateRequest(BaseModel):
    consultation_id: UUID
    patient_id: UUID
    prescriber_id: UUID
    valid_from: date
    valid_until: date | None = None
    items: list[PrescriptionItemRequest] = Field(min_length=1)


class PrescriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    patient_id: UUID
    consultation_id: UUID
    status: str
    valid_from: date
    valid_until: date | None
    finalized_at: datetime | None
    interaction_status: str | None = None
    interaction_message: str | None = None
    allergy_conflicts: list[str] = []
    duplicate_therapy: list[str] = []


def response(p: Prescription) -> PrescriptionResponse:
    return PrescriptionResponse(
        id=p.id,
        patient_id=p.patient_id,
        consultation_id=p.consultation_id,
        status=p.status.value,
        valid_from=p.valid_from,
        valid_until=p.valid_until,
        finalized_at=p.finalized_at,
        interaction_status=p.safety.interaction_status.value if p.safety else None,
        interaction_message=p.safety.interaction_message if p.safety else None,
        allergy_conflicts=list(p.safety.allergy_conflicts) if p.safety else [],
        duplicate_therapy=list(p.safety.duplicate_therapy) if p.safety else [],
    )
