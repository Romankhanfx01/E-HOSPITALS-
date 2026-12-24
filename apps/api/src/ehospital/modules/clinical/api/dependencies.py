from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import get_audit_writer, get_db
from ehospital.shared.audit import AuditWriter

from ..application.service import ConsultationService, PrescriptionService
from ..domain.ports import NullInteractionProvider
from ..infrastructure.prescription_repository import PgPrescriptionRepository
from ..infrastructure.repository import PgConsultationRepository


def get_consultation_service(
    session: Session = Depends(get_db), audit_writer: AuditWriter = Depends(get_audit_writer)
) -> ConsultationService:
    return ConsultationService(PgConsultationRepository(session), audit_writer)


def get_prescription_service(
    session: Session = Depends(get_db), audit_writer: AuditWriter = Depends(get_audit_writer)
) -> PrescriptionService:
    return PrescriptionService(
        prescriptions=PgPrescriptionRepository(session),
        consultations=PgConsultationRepository(session),
        interaction_provider=NullInteractionProvider(),
        audit_writer=audit_writer,
    )
