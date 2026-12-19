"""Organization HTTP routes (ADM-001..ADM-004).

All endpoints require a bearer token and are tenant-scoped to the caller's hospital.
Master-data removal is rejected once the record is in use; callers deactivate instead.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from ehospital.modules.identity.contracts import CurrentUser
from ehospital.modules.organization.api.dependencies import (
    get_catalog_service,
    get_hospital_admin_service,
    get_workforce_service,
    require_permissions,
)
from ehospital.modules.organization.api.schemas import (
    BranchCreateRequest,
    BranchResponse,
    BranchUpdateRequest,
    CredentialAlertResponse,
    DepartmentCreateRequest,
    DepartmentResponse,
    DepartmentUpdateRequest,
    DoctorCreateRequest,
    DoctorResponse,
    DoctorUpdateRequest,
    HospitalProfileResponse,
    HospitalProfileUpdateRequest,
    HospitalSettingsHistoryEntry,
    HospitalSettingsResponse,
    HospitalSettingsSchema,
    HospitalSettingsUpdateRequest,
    ServiceCreateRequest,
    ServicePriceCreateRequest,
    ServicePriceResponse,
    ServiceResponse,
    ServiceUpdateRequest,
    StaffCreateRequest,
    StaffResponse,
    StaffUpdateRequest,
)
from ehospital.modules.organization.application.commands import (
    AddServicePriceCommand,
    CreateBranchCommand,
    CreateDepartmentCommand,
    CreateDoctorCommand,
    CreateServiceCommand,
    CreateStaffCommand,
    UpdateBranchCommand,
    UpdateDepartmentCommand,
    UpdateDoctorCommand,
    UpdateHospitalProfileCommand,
    UpdateHospitalSettingsCommand,
    UpdateServiceCommand,
    UpdateStaffCommand,
)
from ehospital.modules.organization.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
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
from ehospital.modules.organization.domain.branch import Branch
from ehospital.modules.organization.domain.department import Department
from ehospital.modules.organization.domain.hospital import Hospital, HospitalSettings
from ehospital.modules.organization.domain.service import Service, ServicePrice
from ehospital.modules.organization.domain.staff import Doctor, Staff
from ehospital.shared.errors import AppError

router = APIRouter(prefix="/api/v1/organization", tags=["organization"])


@contextmanager
def _map_errors() -> Iterator[None]:
    try:
        yield
    except AuthorizationError as exc:
        raise AppError("FORBIDDEN", str(exc), status_code=403) from exc
    except NotFoundError as exc:
        raise AppError("NOT_FOUND", str(exc), status_code=404) from exc
    except ConflictError as exc:
        raise AppError("CONFLICT", str(exc), status_code=409) from exc
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", str(exc), status_code=422) from exc


def _profile(hospital: Hospital) -> HospitalProfileResponse:
    return HospitalProfileResponse(
        id=hospital.id,
        code=hospital.code,
        name=hospital.name,
        legal_name=hospital.legal_name,
        timezone=hospital.timezone,
        currency_code=hospital.currency_code,
        status=hospital.status,
        address=hospital.address,
        phone=hospital.phone,
        email=hospital.email,
        website=hospital.website,
        logo_url=hospital.logo_url,
        registration_no=hospital.registration_no,
        licence_no=hospital.licence_no,
        settings_version=hospital.settings_version,
    )


def _branch(branch: Branch) -> BranchResponse:
    return BranchResponse(
        id=branch.id,
        code=branch.code,
        name=branch.name,
        address=branch.address,
        phone=branch.phone,
        status=branch.status.value,
    )


def _department(department: Department) -> DepartmentResponse:
    return DepartmentResponse(
        id=department.id,
        branch_id=department.branch_id,
        code=department.code,
        name=department.name,
        department_type=department.department_type,
        head_user_id=department.head_user_id,
        opd_days=list(department.opd_days),
        operating_hours=dict(department.operating_hours),
        status=department.status.value,
    )


def _staff(staff: Staff) -> StaffResponse:
    return StaffResponse(
        id=staff.id,
        branch_id=staff.branch_id,
        employee_no=staff.employee_no,
        full_name=staff.full_name,
        department_id=staff.department_id,
        phone=staff.phone,
        email=staff.email,
        designation=staff.designation,
        joining_date=staff.joining_date,
        cnic_last4=staff.cnic_last4,
        status=staff.status.value,
    )


def _doctor(doctor: Doctor) -> DoctorResponse:
    return DoctorResponse(
        id=doctor.id,
        staff_id=doctor.staff_id,
        registration_no=doctor.registration_no,
        specialty=doctor.specialty,
        qualification=doctor.qualification,
        consultation_fee=doctor.consultation_fee,
        credential_expiry=doctor.credential_expiry,
        credential_alert_days=doctor.credential_alert_days,
        status=doctor.status.value,
    )


def _service(service: Service) -> ServiceResponse:
    return ServiceResponse(
        id=service.id,
        code=service.code,
        name=service.name,
        category=service.category,
        department_id=service.department_id,
        description=service.description,
        tax_applicable=service.tax_applicable,
        status=service.status.value,
    )


def _price(price: ServicePrice) -> ServicePriceResponse:
    return ServicePriceResponse(
        id=price.id,
        service_id=price.service_id,
        branch_id=price.branch_id,
        payer_code=price.payer_code,
        amount=price.amount,
        effective_from=price.effective_from,
        effective_to=price.effective_to,
        change_reason=price.change_reason,
        created_by=price.created_by,
        created_at=price.created_at,
    )


# ------------------------------------------------------------------ hospital


@router.get("/hospital", response_model=HospitalProfileResponse)
def get_hospital(
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> HospitalProfileResponse:
    with _map_errors():
        return _profile(service.get_hospital(current.to_actor()))


@router.patch("/hospital/profile", response_model=HospitalProfileResponse)
def update_hospital_profile(
    payload: HospitalProfileUpdateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> HospitalProfileResponse:
    with _map_errors():
        hospital = service.update_profile(
            UpdateHospitalProfileCommand(
                name=payload.name,
                legal_name=payload.legal_name,
                timezone=payload.timezone,
                currency_code=payload.currency_code,
                address=payload.address,
                phone=payload.phone,
                email=payload.email,
                website=payload.website,
                logo_url=payload.logo_url,
                registration_no=payload.registration_no,
                licence_no=payload.licence_no,
            ),
            current.to_actor(),
        )
        return _profile(hospital)


@router.get("/hospital/settings", response_model=HospitalSettingsResponse)
def get_hospital_settings(
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> HospitalSettingsResponse:
    with _map_errors():
        hospital = service.get_hospital(current.to_actor())
        return HospitalSettingsResponse(
            settings=hospital.settings.to_dict(), version=hospital.settings_version
        )


@router.put("/hospital/settings", response_model=HospitalSettingsResponse)
def update_hospital_settings(
    payload: HospitalSettingsUpdateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> HospitalSettingsResponse:
    with _map_errors():
        schema: HospitalSettingsSchema = payload.settings
        settings = HospitalSettings(
            date_format=schema.date_format,
            invoice_format=schema.invoice_format,
            receipt_format=schema.receipt_format,
            token_prefix=schema.token_prefix,
            notification_channels=tuple(schema.notification_channels),
            queue_priority_categories=tuple(schema.queue_priority_categories),
        )
        hospital = service.update_settings(
            UpdateHospitalSettingsCommand(
                settings=settings,
                expected_version=payload.expected_version,
                reason=payload.reason,
            ),
            current.to_actor(),
        )
        return HospitalSettingsResponse(
            settings=hospital.settings.to_dict(), version=hospital.settings_version
        )


@router.get("/hospital/settings/history", response_model=list[HospitalSettingsHistoryEntry])
def get_hospital_settings_history(
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> list[HospitalSettingsHistoryEntry]:
    with _map_errors():
        rows = service.list_settings_history(current.to_actor())
        return [
            HospitalSettingsHistoryEntry(
                version=int(str(row["version"])),
                settings=dict(row["settings"]) if isinstance(row["settings"], dict) else {},
                changed_by=str(row["changed_by"]) if row.get("changed_by") else None,
                changed_at=str(row["changed_at"]) if row.get("changed_at") else None,
                reason=str(row["reason"]) if row.get("reason") else None,
            )
            for row in rows
        ]


# ------------------------------------------------------------------ branches


@router.get("/branches", response_model=list[BranchResponse])
def list_branches(
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> list[BranchResponse]:
    with _map_errors():
        return [_branch(row) for row in service.list_branches(current.to_actor())]


@router.post("/branches", response_model=BranchResponse, status_code=201)
def create_branch(
    payload: BranchCreateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> BranchResponse:
    with _map_errors():
        branch = service.create_branch(
            CreateBranchCommand(
                code=payload.code,
                name=payload.name,
                address=payload.address,
                phone=payload.phone,
            ),
            current.to_actor(),
        )
        return _branch(branch)


@router.patch("/branches/{branch_id}", response_model=BranchResponse)
def update_branch(
    branch_id: UUID,
    payload: BranchUpdateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> BranchResponse:
    with _map_errors():
        branch = service.update_branch(
            UpdateBranchCommand(
                branch_id=branch_id,
                name=payload.name,
                address=payload.address,
                phone=payload.phone,
            ),
            current.to_actor(),
        )
        return _branch(branch)


@router.post("/branches/{branch_id}/deactivate", response_model=BranchResponse)
def deactivate_branch(
    branch_id: UUID,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> BranchResponse:
    with _map_errors():
        return _branch(service.deactivate_branch(branch_id, current.to_actor()))


# ------------------------------------------------------------------ departments


@router.get("/departments", response_model=list[DepartmentResponse])
def list_departments(
    branch_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> list[DepartmentResponse]:
    with _map_errors():
        return [_department(row) for row in service.list_departments(current.to_actor(), branch_id)]


@router.post("/departments", response_model=DepartmentResponse, status_code=201)
def create_department(
    payload: DepartmentCreateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> DepartmentResponse:
    with _map_errors():
        department = service.create_department(
            CreateDepartmentCommand(
                branch_id=payload.branch_id,
                code=payload.code,
                name=payload.name,
                department_type=payload.department_type,
                head_user_id=payload.head_user_id,
                opd_days=tuple(payload.opd_days),
                operating_hours=dict(payload.operating_hours),
            ),
            current.to_actor(),
        )
        return _department(department)


@router.patch("/departments/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: UUID,
    payload: DepartmentUpdateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> DepartmentResponse:
    with _map_errors():
        department = service.update_department(
            UpdateDepartmentCommand(
                department_id=department_id,
                name=payload.name,
                department_type=payload.department_type,
                head_user_id=payload.head_user_id,
                opd_days=tuple(payload.opd_days),
                operating_hours=dict(payload.operating_hours),
            ),
            current.to_actor(),
        )
        return _department(department)


@router.post("/departments/{department_id}/deactivate", response_model=DepartmentResponse)
def deactivate_department(
    department_id: UUID,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> DepartmentResponse:
    with _map_errors():
        return _department(service.deactivate_department(department_id, current.to_actor()))


@router.delete("/departments/{department_id}", status_code=204)
def delete_department(
    department_id: UUID,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: HospitalAdminService = Depends(get_hospital_admin_service),
) -> None:
    with _map_errors():
        service.delete_department(department_id, current.to_actor())


# ------------------------------------------------------------------ staff


@router.get("/staff", response_model=list[StaffResponse])
def list_staff(
    branch_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: WorkforceService = Depends(get_workforce_service),
) -> list[StaffResponse]:
    with _map_errors():
        return [
            _staff(row)
            for row in service.list_staff(
                current.to_actor(), branch_id=branch_id, department_id=department_id
            )
        ]


@router.post("/staff", response_model=StaffResponse, status_code=201)
def create_staff(
    payload: StaffCreateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: WorkforceService = Depends(get_workforce_service),
) -> StaffResponse:
    with _map_errors():
        staff = service.create_staff(
            CreateStaffCommand(
                branch_id=payload.branch_id,
                employee_no=payload.employee_no,
                full_name=payload.full_name,
                department_id=payload.department_id,
                phone=payload.phone,
                email=payload.email,
                designation=payload.designation,
                joining_date=payload.joining_date,
                cnic=payload.cnic,
            ),
            current.to_actor(),
        )
        return _staff(staff)


@router.patch("/staff/{staff_id}", response_model=StaffResponse)
def update_staff(
    staff_id: UUID,
    payload: StaffUpdateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: WorkforceService = Depends(get_workforce_service),
) -> StaffResponse:
    with _map_errors():
        staff = service.update_staff(
            UpdateStaffCommand(
                staff_id=staff_id,
                full_name=payload.full_name,
                department_id=payload.department_id,
                phone=payload.phone,
                email=payload.email,
                designation=payload.designation,
            ),
            current.to_actor(),
        )
        return _staff(staff)


@router.post("/staff/{staff_id}/deactivate", response_model=StaffResponse)
def deactivate_staff(
    staff_id: UUID,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: WorkforceService = Depends(get_workforce_service),
) -> StaffResponse:
    with _map_errors():
        return _staff(service.deactivate_staff(staff_id, current.to_actor()))


# ------------------------------------------------------------------ doctors


@router.get("/doctors", response_model=list[DoctorResponse])
def list_doctors(
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: WorkforceService = Depends(get_workforce_service),
) -> list[DoctorResponse]:
    with _map_errors():
        return [_doctor(row) for row in service.list_doctors(current.to_actor())]


@router.get("/doctors/credential-alerts", response_model=list[CredentialAlertResponse])
def doctor_credential_alerts(
    on_date: date | None = Query(default=None),
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: WorkforceService = Depends(get_workforce_service),
) -> list[CredentialAlertResponse]:
    with _map_errors():
        rows = service.credential_alerts(current.to_actor(), on_date)
        return [
            CredentialAlertResponse(
                doctor_id=str(row["doctor_id"]),
                staff_id=str(row["staff_id"]),
                registration_no=str(row["registration_no"]),
                credential_expiry=str(row["credential_expiry"]),
                days_remaining=int(str(row["days_remaining"])),
                status=str(row["status"]),
                alert_days=int(str(row["alert_days"])),
            )
            for row in rows
        ]


@router.post("/doctors", response_model=DoctorResponse, status_code=201)
def create_doctor(
    payload: DoctorCreateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: WorkforceService = Depends(get_workforce_service),
) -> DoctorResponse:
    with _map_errors():
        doctor = service.create_doctor(
            CreateDoctorCommand(
                staff_id=payload.staff_id,
                registration_no=payload.registration_no,
                credential_expiry=payload.credential_expiry,
                specialty=payload.specialty,
                qualification=payload.qualification,
                consultation_fee=payload.consultation_fee,
                credential_alert_days=payload.credential_alert_days,
            ),
            current.to_actor(),
        )
        return _doctor(doctor)


@router.patch("/doctors/{doctor_id}", response_model=DoctorResponse)
def update_doctor(
    doctor_id: UUID,
    payload: DoctorUpdateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: WorkforceService = Depends(get_workforce_service),
) -> DoctorResponse:
    with _map_errors():
        doctor = service.update_doctor(
            UpdateDoctorCommand(
                doctor_id=doctor_id,
                registration_no=payload.registration_no,
                credential_expiry=payload.credential_expiry,
                specialty=payload.specialty,
                qualification=payload.qualification,
                consultation_fee=payload.consultation_fee,
                credential_alert_days=payload.credential_alert_days,
            ),
            current.to_actor(),
        )
        return _doctor(doctor)


@router.post("/doctors/{doctor_id}/deactivate", response_model=DoctorResponse)
def deactivate_doctor(
    doctor_id: UUID,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: WorkforceService = Depends(get_workforce_service),
) -> DoctorResponse:
    with _map_errors():
        return _doctor(service.deactivate_doctor(doctor_id, current.to_actor()))


# ------------------------------------------------------------------ services and prices


@router.get("/services", response_model=list[ServiceResponse])
def list_services(
    category: str | None = Query(default=None),
    status: str | None = Query(default=None),
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: ServiceCatalogService = Depends(get_catalog_service),
) -> list[ServiceResponse]:
    with _map_errors():
        return [
            _service(row)
            for row in service.list_services(current.to_actor(), category=category, status=status)
        ]


@router.post("/services", response_model=ServiceResponse, status_code=201)
def create_service(
    payload: ServiceCreateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: ServiceCatalogService = Depends(get_catalog_service),
) -> ServiceResponse:
    with _map_errors():
        created = service.create_service(
            CreateServiceCommand(
                code=payload.code,
                name=payload.name,
                category=payload.category,
                department_id=payload.department_id,
                description=payload.description,
                tax_applicable=payload.tax_applicable,
            ),
            current.to_actor(),
        )
        return _service(created)


@router.patch("/services/{service_id}", response_model=ServiceResponse)
def update_service(
    service_id: UUID,
    payload: ServiceUpdateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: ServiceCatalogService = Depends(get_catalog_service),
) -> ServiceResponse:
    with _map_errors():
        updated = service.update_service(
            UpdateServiceCommand(
                service_id=service_id,
                name=payload.name,
                category=payload.category,
                department_id=payload.department_id,
                description=payload.description,
                tax_applicable=payload.tax_applicable,
            ),
            current.to_actor(),
        )
        return _service(updated)


@router.post("/services/{service_id}/deactivate", response_model=ServiceResponse)
def deactivate_service(
    service_id: UUID,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: ServiceCatalogService = Depends(get_catalog_service),
) -> ServiceResponse:
    with _map_errors():
        return _service(service.deactivate_service(service_id, current.to_actor()))


@router.delete("/services/{service_id}", status_code=204)
def delete_service(
    service_id: UUID,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: ServiceCatalogService = Depends(get_catalog_service),
) -> None:
    with _map_errors():
        service.delete_service(service_id, current.to_actor())


@router.get("/services/{service_id}/prices", response_model=list[ServicePriceResponse])
def list_service_prices(
    service_id: UUID,
    branch_id: UUID | None = Query(default=None),
    payer_code: str | None = Query(default=None),
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: ServiceCatalogService = Depends(get_catalog_service),
) -> list[ServicePriceResponse]:
    with _map_errors():
        return [
            _price(row)
            for row in service.list_prices(
                service_id, current.to_actor(), branch_id=branch_id, payer_code=payer_code
            )
        ]


@router.post("/services/{service_id}/prices", response_model=ServicePriceResponse, status_code=201)
def add_service_price(
    service_id: UUID,
    payload: ServicePriceCreateRequest,
    current: CurrentUser = Depends(require_permissions("organization:manage")),
    service: ServiceCatalogService = Depends(get_catalog_service),
) -> ServicePriceResponse:
    with _map_errors():
        price = service.add_price(
            AddServicePriceCommand(
                service_id=service_id,
                branch_id=payload.branch_id,
                payer_code=payload.payer_code,
                amount=payload.amount,
                effective_from=payload.effective_from,
                reason=payload.reason,
            ),
            current.to_actor(),
        )
        return _price(price)


@router.get("/services/{service_id}/price", response_model=ServicePriceResponse | None)
def resolve_service_price(
    service_id: UUID,
    branch_id: UUID = Query(...),
    payer_code: str = Query(default="SELF"),
    on_date: date | None = Query(default=None),
    current: CurrentUser = Depends(require_permissions("organization:read")),
    service: ServiceCatalogService = Depends(get_catalog_service),
) -> ServicePriceResponse | None:
    with _map_errors():
        resolved = service.resolve_price(
            service_id,
            current.to_actor(),
            branch_id=branch_id,
            payer_code=payer_code,
            on_date=on_date,
        )
        return _price(resolved) if resolved is not None else None
