"""Appointment use cases; all mutations are scoped, audited and append events."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.services.base import AuditedService
from ehospital.modules.organization.contracts import (
    ConflictError,
    NotFoundError,
    ScheduleAvailabilityPort,
)
from ehospital.modules.patient.contracts import PatientService
from ehospital.modules.reception.application.commands import (
    BookAppointmentCommand,
    CancelAppointmentCommand,
    NoShowAppointmentCommand,
    RescheduleAppointmentCommand,
)
from ehospital.modules.reception.domain.appointment import Appointment, AppointmentStatus
from ehospital.modules.reception.domain.ports import AppointmentRepository
from ehospital.shared.audit import AuditWriter


class AppointmentService(AuditedService):
    def __init__(
        self,
        *,
        appointments: AppointmentRepository,
        patients: PatientService,
        audit_writer: AuditWriter | None = None,
        availability: ScheduleAvailabilityPort | None = None,
    ) -> None:
        super().__init__(audit_writer)
        self._appointments = appointments
        self._patients = patients
        self._availability = availability

    def book(self, cmd: BookAppointmentCommand, actor: ActingUser) -> Appointment:
        self.require(actor, "reception:appointment_manage")
        if cmd.branch_id != actor.branch_id:
            raise NotFoundError("Branch not found")
        patient = self._patients.get(actor, cmd.patient_id)
        patient.ensure_accepts_new_care()
        if self._availability:
            self._availability.validate(
                hospital_id=actor.hospital_id,
                branch_id=cmd.branch_id,
                doctor_id=cmd.doctor_id,
                schedule_id=cmd.schedule_id,
                scheduled_at=cmd.scheduled_at,
            )
        if self._appointments.get_by_number(actor.hospital_id, cmd.appointment_no):
            raise ConflictError("Appointment number already exists")
        appointment = Appointment.book(
            appointment_no=cmd.appointment_no,
            hospital_id=actor.hospital_id,
            branch_id=cmd.branch_id,
            patient_id=cmd.patient_id,
            doctor_id=cmd.doctor_id,
            schedule_id=cmd.schedule_id,
            scheduled_at=cmd.scheduled_at,
            source=cmd.source,
            overbooked=cmd.overbooked,
            overbooking_reason=cmd.overbooking_reason,
        )
        self._appointments.add(appointment)
        self.audit(
            actor,
            "appointment:create",
            "appointments",
            appointment.id,
            after={
                "appointment_no": appointment.appointment_no,
                "patient_id": str(appointment.patient_id),
            },
        )
        return appointment

    def list(
        self,
        actor: ActingUser,
        *,
        from_at: datetime | None = None,
        to_at: datetime | None = None,
    ) -> Sequence[Appointment]:
        self.require(actor, "reception:appointment_manage")
        return self._appointments.list_by_scope(
            actor.hospital_id, actor.branch_id, from_at=from_at, to_at=to_at
        )

    def cancel(self, cmd: CancelAppointmentCommand, actor: ActingUser) -> Appointment:
        self.require(actor, "reception:appointment_manage")
        appointment = self._appointments.get(cmd.appointment_id)
        if (
            appointment is None
            or appointment.hospital_id != actor.hospital_id
            or appointment.branch_id != actor.branch_id
        ):
            raise NotFoundError("Appointment not found")
        updated = appointment.cancel(cmd.reason)
        self._appointments.save(updated, expected_version=appointment.version)
        self.audit(
            actor,
            "appointment:cancel",
            "appointments",
            updated.id,
            before={"status": appointment.status.value},
            after={"status": updated.status.value},
            reason=cmd.reason,
        )
        return updated

    def _scoped(self, appointment_id: UUID, actor: ActingUser) -> Appointment:
        appointment = self._appointments.get(appointment_id)
        if (
            appointment is None
            or appointment.hospital_id != actor.hospital_id
            or appointment.branch_id != actor.branch_id
        ):
            raise NotFoundError("Appointment not found")
        return appointment

    def no_show(self, cmd: NoShowAppointmentCommand, actor: ActingUser) -> Appointment:
        self.require(actor, "reception:appointment_manage")
        appointment = self._scoped(cmd.appointment_id, actor)
        updated = appointment.mark_no_show(cmd.reason)
        self._appointments.save(updated, expected_version=appointment.version)
        self.audit(
            actor,
            "appointment:no_show",
            "appointments",
            updated.id,
            before={"status": appointment.status.value},
            after={"status": updated.status.value},
            reason=cmd.reason,
        )
        return updated

    def reschedule(self, cmd: RescheduleAppointmentCommand, actor: ActingUser) -> Appointment:
        self.require(actor, "reception:appointment_manage")
        appointment = self._scoped(cmd.appointment_id, actor)
        if cmd.scheduled_at.tzinfo is None:
            raise ValueError("scheduled_at must be timezone-aware")
        if not cmd.reason.strip():
            raise ValueError("reschedule reason is required")
        if appointment.status in (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW):
            raise ValueError("appointment cannot be rescheduled")
        if self._availability and appointment.doctor_id is not None:
            self._availability.validate(
                hospital_id=actor.hospital_id,
                branch_id=appointment.branch_id,
                doctor_id=appointment.doctor_id,
                schedule_id=cmd.schedule_id,
                scheduled_at=cmd.scheduled_at,
                exclude_appointment_id=appointment.id,
            )
        updated = Appointment(
            id=appointment.id,
            appointment_no=appointment.appointment_no,
            hospital_id=appointment.hospital_id,
            branch_id=appointment.branch_id,
            patient_id=appointment.patient_id,
            doctor_id=appointment.doctor_id,
            schedule_id=cmd.schedule_id,
            scheduled_at=cmd.scheduled_at,
            status=appointment.status,
            source=appointment.source,
            cancellation_reason=appointment.cancellation_reason,
            no_show_reason=appointment.no_show_reason,
            overbooked=appointment.overbooked,
            overbooking_reason=appointment.overbooking_reason,
            affected_by_leave=appointment.affected_by_leave,
            version=appointment.version + 1,
        )
        self._appointments.save(updated, expected_version=appointment.version)
        self.audit(
            actor,
            "appointment:reschedule",
            "appointments",
            updated.id,
            before={"scheduled_at": appointment.scheduled_at.isoformat()},
            after={"scheduled_at": updated.scheduled_at.isoformat()},
            reason=cmd.reason,
        )
        return updated
