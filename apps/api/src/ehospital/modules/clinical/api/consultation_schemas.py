from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..domain.consultation import Addendum, Consultation, Diagnosis, Vital


class ConsultationCreateRequest(BaseModel):
    visit_id: UUID
    doctor_id: UUID


class ConsultationUpdateRequest(BaseModel):
    note_text: str | None = Field(default=None, max_length=20000)
    assessment: str | None = Field(default=None, max_length=20000)
    plan: str | None = Field(default=None, max_length=20000)
    expected_version: int = Field(gt=0)


class VitalCreateRequest(BaseModel):
    vital_type: str = Field(min_length=1, max_length=80)
    value_numeric: float | None = None
    value_text: str | None = Field(default=None, max_length=200)
    unit: str | None = Field(default=None, max_length=30)
    measured_at: datetime


class DiagnosisCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    description: str = Field(min_length=1, max_length=500)
    is_primary: bool = False


class AddendumCreateRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=5000)


class ConsultationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    visit_id: UUID
    doctor_id: UUID
    note_text: str | None = None
    assessment: str | None = None
    plan: str | None = None
    status: str
    finalized_at: datetime | None
    version: int


class VitalResponse(BaseModel):
    id: UUID
    consultation_id: UUID
    vital_type: str
    value_numeric: float | None
    value_text: str | None
    unit: str | None
    measured_at: datetime
    measured_by: UUID


class DiagnosisResponse(BaseModel):
    id: UUID
    consultation_id: UUID
    code: str
    description: str
    is_primary: bool


class AddendumResponse(BaseModel):
    id: UUID
    consultation_id: UUID
    author_id: UUID
    reason: str
    text: str
    created_at: datetime


def consultation_response(value: Consultation) -> ConsultationResponse:
    return ConsultationResponse(
        id=value.id,
        visit_id=value.visit_id,
        doctor_id=value.doctor_id,
        note_text=value.note_text,
        assessment=value.assessment,
        plan=value.plan,
        status=value.status.value,
        finalized_at=value.finalized_at,
        version=value.version,
    )


def vital_response(value: Vital) -> VitalResponse:
    return VitalResponse(**value.__dict__)


def diagnosis_response(value: Diagnosis) -> DiagnosisResponse:
    return DiagnosisResponse(**value.__dict__)


def addendum_response(value: Addendum) -> AddendumResponse:
    return AddendumResponse(**value.__dict__)
