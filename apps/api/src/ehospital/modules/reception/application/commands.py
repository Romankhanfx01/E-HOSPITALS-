from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from ehospital.modules.reception.domain.appointment import AppointmentSource


@dataclass(frozen=True, slots=True)
class BookAppointmentCommand:
    branch_id: UUID
    patient_id: UUID
    doctor_id: UUID
    scheduled_at: datetime
    appointment_no: str
    schedule_id: UUID | None = None
    source: AppointmentSource = AppointmentSource.BOOKED
    overbooked: bool = False
    overbooking_reason: str | None = None


@dataclass(frozen=True, slots=True)
class CancelAppointmentCommand:
    appointment_id: UUID
    reason: str


@dataclass(frozen=True, slots=True)
class NoShowAppointmentCommand:
    appointment_id: UUID
    reason: str


@dataclass(frozen=True, slots=True)
class RescheduleAppointmentCommand:
    appointment_id: UUID
    scheduled_at: datetime
    schedule_id: UUID | None = None
    reason: str = ""
