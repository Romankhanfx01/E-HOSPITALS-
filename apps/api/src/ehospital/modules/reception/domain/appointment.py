"""Pure appointment lifecycle rules for OPD 2.1."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4


class AppointmentStatus(StrEnum):
    BOOKED = "BOOKED"
    SCHEDULED = "SCHEDULED"
    CANCELLED = "CANCELLED"
    NO_SHOW = "NO_SHOW"


class AppointmentSource(StrEnum):
    BOOKED = "BOOKED"
    WALK_IN = "WALK_IN"
    FOLLOW_UP = "FOLLOW_UP"


@dataclass(frozen=True, slots=True)
class Appointment:
    id: UUID
    appointment_no: str
    hospital_id: UUID
    branch_id: UUID
    patient_id: UUID
    doctor_id: UUID | None
    schedule_id: UUID | None
    scheduled_at: datetime
    status: AppointmentStatus = AppointmentStatus.BOOKED
    source: AppointmentSource = AppointmentSource.BOOKED
    cancellation_reason: str | None = None
    no_show_reason: str | None = None
    overbooked: bool = False
    overbooking_reason: str | None = None
    affected_by_leave: bool = False
    version: int = 1

    @classmethod
    def book(
        cls,
        *,
        appointment_no: str,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID,
        doctor_id: UUID,
        schedule_id: UUID | None,
        scheduled_at: datetime,
        source: AppointmentSource = AppointmentSource.BOOKED,
        overbooked: bool = False,
        overbooking_reason: str | None = None,
    ) -> Appointment:
        if scheduled_at.tzinfo is None:
            raise ValueError("scheduled_at must be timezone-aware")
        if not appointment_no.strip():
            raise ValueError("appointment number is required")
        if overbooked and not (overbooking_reason and overbooking_reason.strip()):
            raise ValueError("overbooking reason is required")
        return cls(
            uuid4(),
            appointment_no.strip(),
            hospital_id,
            branch_id,
            patient_id,
            doctor_id,
            schedule_id,
            scheduled_at,
            source=source,
            overbooked=overbooked,
            overbooking_reason=overbooking_reason.strip() if overbooking_reason else None,
        )

    def cancel(self, reason: str) -> Appointment:
        clean = reason.strip()
        if not clean:
            raise ValueError("cancellation reason is required")
        if self.status == AppointmentStatus.CANCELLED:
            raise ValueError("appointment is already cancelled")
        return self._replace(
            status=AppointmentStatus.CANCELLED, cancellation_reason=clean, version=self.version + 1
        )

    def mark_no_show(self, reason: str) -> Appointment:
        clean = reason.strip()
        if not clean:
            raise ValueError("no-show reason is required")
        if self.status in (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW):
            raise ValueError("appointment cannot be marked no-show")
        return self._replace(
            status=AppointmentStatus.NO_SHOW, no_show_reason=clean, version=self.version + 1
        )

    def flag_affected_by_leave(self) -> Appointment:
        return self._replace(affected_by_leave=True, version=self.version + 1)

    def _replace(self, **changes: object) -> Appointment:
        values = {field: getattr(self, field) for field in self.__dataclass_fields__}
        values.update(changes)
        return Appointment(**values)
