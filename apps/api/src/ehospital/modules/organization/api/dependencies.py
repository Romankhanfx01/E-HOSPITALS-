"""FastAPI dependencies for the Organization module."""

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
from ehospital.modules.organization.application.services.catalog_service import (
    ServiceCatalogService,
)
from ehospital.modules.organization.application.services.hospital_admin_service import (
    HospitalAdminService,
)
from ehospital.modules.organization.application.services.workforce_service import (
    WorkforceService,
)
from ehospital.modules.organization.infrastructure.branch_repository import PgBranchRepository
from ehospital.modules.organization.infrastructure.catalog_repository import (
    PgServicePriceRepository,
    PgServiceRepository,
)
from ehospital.modules.organization.infrastructure.department_repository import (
    PgDepartmentRepository,
)
from ehospital.modules.organization.infrastructure.doctor_repository import PgDoctorRepository
from ehospital.modules.organization.infrastructure.hospital_repository import (
    PgHospitalRepository,
)
from ehospital.modules.organization.infrastructure.staff_repository import PgStaffRepository
from ehospital.modules.organization.infrastructure.user_directory import PgUserDirectory
from ehospital.shared.audit import AuditWriter
from ehospital.shared.errors import AppError


def require_permissions(*codes: str) -> Callable[..., CurrentUser]:
    """Check server-side permissions for organization endpoints and audit denials."""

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


def get_hospital_admin_service(
    session: Session = Depends(get_db),
    audit_writer: AuditWriter = Depends(get_audit_writer),
) -> HospitalAdminService:
    return HospitalAdminService(
        hospital_repo=PgHospitalRepository(session),
        branch_repo=PgBranchRepository(session),
        department_repo=PgDepartmentRepository(session),
        user_directory=PgUserDirectory(session),
        audit_writer=audit_writer,
    )


def get_workforce_service(
    session: Session = Depends(get_db),
    audit_writer: AuditWriter = Depends(get_audit_writer),
) -> WorkforceService:
    return WorkforceService(
        staff_repo=PgStaffRepository(session),
        doctor_repo=PgDoctorRepository(session),
        branch_repo=PgBranchRepository(session),
        department_repo=PgDepartmentRepository(session),
        audit_writer=audit_writer,
    )


def get_catalog_service(
    session: Session = Depends(get_db),
    audit_writer: AuditWriter = Depends(get_audit_writer),
) -> ServiceCatalogService:
    return ServiceCatalogService(
        service_repo=PgServiceRepository(session),
        price_repo=PgServicePriceRepository(session),
        branch_repo=PgBranchRepository(session),
        department_repo=PgDepartmentRepository(session),
        audit_writer=audit_writer,
    )


__all__ = [
    "get_catalog_service",
    "get_hospital_admin_service",
    "get_workforce_service",
    "require_permissions",
]
