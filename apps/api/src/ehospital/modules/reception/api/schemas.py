"""Request and response schemas for Reception appointment endpoints."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from ehospital.modules.reception.domain.appointment import AppointmentSource, AppointmentStatus


class AppointmentCreateRequest(BaseModel):
    branch_id: UUID
    patient_id: UUID
    doctor_id: UUID
    scheduled_at: datetime
    appointment_no: str = Field(min_length=1, max_length=40)
    schedule_id: UUID | None = None
    source: AppointmentSource = AppointmentSource.BOOKED
    overbooked: bool = False
    overbooking_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_overbooking(self) -> AppointmentCreateRequest:
        if self.overbooked and not (self.overbooking_reason and self.overbooking_reason.strip()):
            raise ValueError("overbooking reason is required")
        return self


class AppointmentActionRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class AppointmentRescheduleRequest(BaseModel):
    scheduled_at: datetime
    schedule_id: UUID | None = None
    reason: str = Field(min_length=1, max_length=500)


class AppointmentResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: UUID
    appointment_no: str
    branch_id: UUID
    patient_id: UUID
    doctor_id: UUID
    schedule_id: UUID | None
    scheduled_at: datetime
    status: AppointmentStatus
    source: AppointmentSource
    cancellation_reason: str | None
    no_show_reason: str | None
    overbooked: bool
    overbooking_reason: str | None
    affected_by_leave: bool
    version: int


class AppointmentListResponse(BaseModel):
    items: list[AppointmentResponse]
    total: int
    from_at: datetime | None
    to_at: datetime | None
