"""FastAPI dependencies for the Patient module."""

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
from ehospital.modules.patient.application.services.access_service import PatientAccessService
from ehospital.modules.patient.application.services.consent_service import ConsentService
from ehospital.modules.patient.application.services.patient_service import PatientService
from ehospital.modules.patient.infrastructure.branch_directory import PgBranchDirectory
from ehospital.modules.patient.infrastructure.break_glass_repository import (
    PgBreakGlassRepository,
)
from ehospital.modules.patient.infrastructure.care_relationship_repository import (
    PgCareRelationshipRepository,
)
from ehospital.modules.patient.infrastructure.consent_repository import PgConsentRepository
from ehospital.modules.patient.infrastructure.mrn_sequence_repository import (
    PgMrnSequenceRepository,
)
from ehospital.modules.patient.infrastructure.patient_identifier_repository import (
    PgPatientIdentifierRepository,
)
from ehospital.modules.patient.infrastructure.patient_repository import PgPatientRepository
from ehospital.modules.patient.infrastructure.patient_timeline_repository import (
    PgPatientTimelineRepository,
)
from ehospital.shared.audit import AuditWriter
from ehospital.shared.errors import AppError
from ehospital.shared.outbox_store import PgOutboxRepository


def require_permissions(*codes: str) -> Callable[..., CurrentUser]:
    """Check server-side permissions for patient endpoints and audit denials."""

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
            session.commit()  # persist access:denied before failing the request
            raise
        return current

    return dependency


def get_patient_service(
    session: Session = Depends(get_db),
    audit_writer: AuditWriter = Depends(get_audit_writer),
) -> PatientService:
    return PatientService(
        patient_repo=PgPatientRepository(session),
        mrn_repo=PgMrnSequenceRepository(session),
        identifier_repo=PgPatientIdentifierRepository(session),
        audit_writer=audit_writer,
        timeline_repo=PgPatientTimelineRepository(session),
        outbox=PgOutboxRepository(session),
        branch_directory=PgBranchDirectory(session),
    )


def get_consent_service(
    session: Session = Depends(get_db),
    audit_writer: AuditWriter = Depends(get_audit_writer),
) -> ConsentService:
    return ConsentService(
        patient_repo=PgPatientRepository(session),
        consent_repo=PgConsentRepository(session),
        audit_writer=audit_writer,
        outbox=PgOutboxRepository(session),
    )


def get_access_service(
    session: Session = Depends(get_db),
    audit_writer: AuditWriter = Depends(get_audit_writer),
) -> PatientAccessService:
    return PatientAccessService(
        patient_repo=PgPatientRepository(session),
        care_repo=PgCareRelationshipRepository(session),
        break_glass_repo=PgBreakGlassRepository(session),
        audit_writer=audit_writer,
    )


__all__ = [
    "get_access_service",
    "get_consent_service",
    "get_patient_service",
    "require_permissions",
]
