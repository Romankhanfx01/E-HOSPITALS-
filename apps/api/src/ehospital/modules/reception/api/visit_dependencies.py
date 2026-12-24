from fastapi import Depends
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import get_audit_writer, get_db
from ehospital.modules.patient.api.dependencies import get_patient_service
from ehospital.modules.patient.contracts import PatientService
from ehospital.modules.reception.application.visit_service import VisitService
from ehospital.modules.reception.infrastructure.appointment_repository import (
    PgAppointmentRepository,
)
from ehospital.modules.reception.infrastructure.visit_repository import (
    PgTokenRepository,
    PgVisitRepository,
)
from ehospital.shared.audit import AuditWriter


def get_visit_service(
    session: Session = Depends(get_db),  # noqa: B008
    audit_writer: AuditWriter = Depends(get_audit_writer),  # noqa: B008
    patients: PatientService = Depends(get_patient_service),  # noqa: B008
) -> VisitService:
    return VisitService(
        visits=PgVisitRepository(session),
        tokens=PgTokenRepository(session),
        patients=patients,
        appointments=PgAppointmentRepository(session),
        audit_writer=audit_writer,
    )
