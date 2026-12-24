from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from ehospital.modules.reception.domain.visit import TokenStatus


class VisitCreateRequest(BaseModel):
    patient_id: UUID
    visit_no: str = Field(min_length=1, max_length=60)
    visit_type: str = Field(min_length=1, max_length=30)
    department_id: UUID | None = None
    appointment_id: UUID | None = None


class TokenCreateRequest(BaseModel):
    visit_id: UUID
    token_no: str = Field(min_length=1, max_length=30)
    priority: str = Field(default="NORMAL", max_length=20)
    department_id: UUID | None = None
    doctor_id: UUID | None = None


class TokenTransitionRequest(BaseModel):
    status: TokenStatus


class VisitResponse(BaseModel):
    id: UUID
    visit_no: str
    branch_id: UUID
    patient_id: UUID
    department_id: UUID | None
    appointment_id: UUID | None
    visit_type: str
    status: str
    checked_in_at: datetime | None
    closed_at: datetime | None
    version: int


class TokenResponse(BaseModel):
    id: UUID
    visit_id: UUID
    branch_id: UUID
    token_no: str
    department_id: UUID | None
    doctor_id: UUID | None
    priority: str
    status: TokenStatus
    issued_at: datetime | None
    called_at: datetime | None
    completed_at: datetime | None
    version: int
