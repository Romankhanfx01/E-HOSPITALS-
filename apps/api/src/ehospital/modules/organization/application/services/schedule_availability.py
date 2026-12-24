"""Schedule scope, working-hours, leave and capacity validation for appointments."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from ehospital.modules.organization.domain.ports import LeaveRepository, ScheduleRepository
from ehospital.modules.reception.domain.appointment import AppointmentStatus
from ehospital.modules.reception.domain.ports import AppointmentRepository


class ScheduleAvailabilityService:
    def __init__(
        self,
        *,
        schedules: ScheduleRepository,
        leaves: LeaveRepository,
        appointments: AppointmentRepository,
    ) -> None:
        self._schedules = schedules
        self._leaves = leaves
        self._appointments = appointments

    def validate(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        doctor_id: UUID,
        schedule_id: UUID | None,
        scheduled_at: datetime,
        exclude_appointment_id: UUID | None = None,
    ) -> None:
        if schedule_id is None:
            return  # Legacy walk-in appointments have no recurring schedule.
        schedule = self._schedules.get(schedule_id)
        if (
            schedule is None
            or schedule.hospital_id != hospital_id
            or schedule.branch_id != branch_id
        ):
            raise ValueError("schedule is outside the appointment scope")
        if schedule.doctor_id != doctor_id:
            raise ValueError("schedule doctor does not match appointment doctor")
        if not schedule.slots_for(scheduled_at.date()) or scheduled_at not in schedule.slots_for(
            scheduled_at.date()
        ):
            raise ValueError("appointment is outside schedule hours or validity")
        end = scheduled_at + timedelta(minutes=schedule.slot_duration_minutes)
        leaves = self._leaves.list_by_scope(
            hospital_id, branch_id, doctor_id=doctor_id, from_at=scheduled_at, to_at=end
        )
        if any(leave.overlaps(scheduled_at, end) for leave in leaves):
            raise ValueError("doctor is on leave for the requested slot")
        existing = self._appointments.list_by_scope(
            hospital_id, branch_id, from_at=scheduled_at, to_at=end
        )
        occupied = sum(
            1
            for item in existing
            if item.schedule_id == schedule_id
            and item.doctor_id == doctor_id
            and item.scheduled_at == scheduled_at
            and item.status not in (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW)
            and item.id != exclude_appointment_id
        )
        if occupied >= schedule.maximum_patients:
            raise ValueError("schedule capacity is full")
