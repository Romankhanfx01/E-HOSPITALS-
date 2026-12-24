from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.errors import ConflictError, NotFoundError
from ehospital.modules.organization.application.services.base import AuditedService
from ehospital.modules.patient.contracts import PatientService
from ehospital.modules.reception.domain.appointment import AppointmentStatus
from ehospital.modules.reception.domain.ports import AppointmentRepository
from ehospital.modules.reception.domain.visit import Token, TokenStatus, Visit
from ehospital.modules.reception.domain.visit_ports import TokenRepository, VisitRepository
from ehospital.shared.audit import AuditWriter


class VisitService(AuditedService):
    def __init__(
        self,
        *,
        visits: VisitRepository,
        tokens: TokenRepository,
        patients: PatientService,
        appointments: AppointmentRepository,
        audit_writer: AuditWriter | None = None,
    ) -> None:
        super().__init__(audit_writer)
        self.visits = visits
        self.tokens = tokens
        self.patients = patients
        self.appointments = appointments

    def check_in(
        self,
        *,
        actor: ActingUser,
        patient_id: UUID,
        visit_no: str,
        visit_type: str,
        department_id: UUID | None,
        appointment_id: UUID | None,
    ) -> Visit:
        self.require(actor, "reception:visit_manage")
        patient = self.patients.get(actor, patient_id)
        patient.ensure_accepts_new_care()
        if appointment_id is not None:
            appointment = self.appointments.get(appointment_id)
            if (
                appointment is None
                or appointment.hospital_id != actor.hospital_id
                or appointment.branch_id != actor.branch_id
            ):
                raise NotFoundError("Appointment not found")
            if appointment.patient_id != patient_id:
                raise ValueError("Appointment does not belong to this patient")
            if appointment.status in (
                AppointmentStatus.CANCELLED,
                AppointmentStatus.NO_SHOW,
            ):
                raise ValueError("Cancelled or no-show appointments cannot be checked in")
            if self.visits.get_by_appointment(actor.hospital_id, appointment_id) is not None:
                raise ConflictError("Appointment has already been checked in")
        if self.visits.get_by_number(actor.hospital_id, visit_no):
            raise ConflictError("Visit number already exists")
        v = Visit.check_in(
            visit_no=visit_no,
            hospital_id=actor.hospital_id,
            branch_id=actor.branch_id,
            patient_id=patient_id,
            visit_type=visit_type,
            department_id=department_id,
            appointment_id=appointment_id,
            checked_in_at=datetime.now(UTC),
        )
        self.visits.add(v)
        self.audit(
            actor,
            "visit:check_in",
            "patient_visits",
            v.id,
            after={"visit_no": v.visit_no, "patient_id": str(v.patient_id)},
        )
        return v

    def issue_token(
        self,
        *,
        actor: ActingUser,
        visit_id: UUID,
        token_no: str,
        priority: str,
        department_id: UUID | None,
        doctor_id: UUID | None,
    ) -> Token:
        self.require(actor, "reception:queue_manage")
        v = self._visit(visit_id, actor)
        patient = self.patients.get(actor, v.patient_id)
        patient.ensure_accepts_new_care()
        t = Token.issue(
            visit=v,
            token_no=token_no,
            priority=priority,
            issued_at=datetime.now(UTC),
            department_id=department_id,
            doctor_id=doctor_id,
        )
        self.tokens.add(t)
        self.audit(
            actor,
            "queue:token_issue",
            "opd_tokens",
            t.id,
            after={"token_no": t.token_no, "visit_id": str(v.id)},
        )
        return t

    def transition(self, *, actor: ActingUser, token_id: UUID, status: TokenStatus) -> Token:
        self.require(actor, "reception:queue_manage")
        t = self.tokens.get(token_id)
        if t is None or t.hospital_id != actor.hospital_id or t.branch_id != actor.branch_id:
            raise NotFoundError("Token not found")
        updated = t.transition(status, at=datetime.now(UTC))
        self.tokens.save(updated, expected_version=t.version)
        self.audit(
            actor,
            "queue:token_transition",
            "opd_tokens",
            t.id,
            before={"status": t.status.value},
            after={"status": updated.status.value},
        )
        return updated

    def list_queue(self, actor: ActingUser) -> Sequence[Token]:
        self.require(actor, "reception:queue_read")
        return self.tokens.list_by_scope(actor.hospital_id, actor.branch_id)

    def _visit(self, visit_id: UUID, actor: ActingUser) -> Visit:
        v = self.visits.get(visit_id)
        if v is None or v.hospital_id != actor.hospital_id or v.branch_id != actor.branch_id:
            raise NotFoundError("Visit not found")
        return v
