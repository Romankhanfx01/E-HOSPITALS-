"""FastAPI dependencies for Reception."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import (
    CurrentUser,
    enforce_permission,
    get_audit_writer,
    get_current_user,
    get_db,
)
from ehospital.modules.organization.contracts import build_schedule_availability
from ehospital.modules.patient.api.dependencies import get_patient_service
from ehospital.modules.patient.contracts import PatientService
from ehospital.modules.reception.application.service import AppointmentService
from ehospital.modules.reception.infrastructure.appointment_repository import (
    PgAppointmentRepository,
)
from ehospital.shared.audit import AuditWriter
from ehospital.shared.errors import AppError


def require_permissions(*codes: str) -> Callable[..., CurrentUser]:
    def dependency(
        request: Request,
        current: CurrentUser = Depends(get_current_user),
        audit_writer: AuditWriter = Depends(get_audit_writer),
        session: Session = Depends(get_db),
    ) -> CurrentUser:
        if current.must_change_password:
            raise AppError(
                "PASSWORD_CHANGE_REQUIRED",
                "Password change required before continuing",
                status_code=403,
            )
        request.state.user_id = current.user_id
        request.state.hospital_id = current.hospital_id
        request.state.branch_id = current.branch_id
        request.state.permissions = set(current.permissions)
        try:
            enforce_permission(request, codes, audit_writer)
        except AppError:
            session.commit()
            raise
        return current

    return dependency


def get_appointment_service(
    session: Session = Depends(get_db),
    audit_writer: AuditWriter = Depends(get_audit_writer),
    patients: PatientService = Depends(get_patient_service),
) -> AppointmentService:
    appointments = PgAppointmentRepository(session)
    return AppointmentService(
        appointments=appointments,
        patients=patients,
        audit_writer=audit_writer,
        availability=build_schedule_availability(session, appointments),
    )
