"""HTTP API for the laboratory catalogue (Phase 3.1, LAB-001)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.modules.organization.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.shared.audit import AuditWriter
from ehospital.shared.errors import AppError

from .application import (
    CreateLabParameter,
    CreateLabProfile,
    CreateLabTest,
    CreateReferenceRange,
    LabCatalogueService,
    StageLabImport,
    UpdateLabParameter,
    UpdateLabProfile,
    UpdateLabTest,
)
from .domain import LabCatalogueImport, LabParameter, LabProfile, LabTest, ReferenceRange
from .infrastructure import PgLabCatalogueRepository

router = APIRouter(prefix="/api/v1/lab", tags=["laboratory catalogue"])


class LabTestRequest(BaseModel):
    code: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=180)
    category: str = Field(default="BIOCHEMISTRY", max_length=60)
    specimen_type: str | None = Field(default=None, max_length=80)
    department_id: UUID | None = None
    loinc_code: str | None = Field(default=None, max_length=40)
    specimen_quantity: str | None = Field(default=None, max_length=80)
    container: str | None = Field(default=None, max_length=80)
    preparation_instructions: str | None = None
    expected_tat_minutes: int | None = Field(default=None, ge=1)
    service_id: UUID | None = None


class LabTestUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    category: str | None = Field(default=None, max_length=60)
    specimen_type: str | None = Field(default=None, max_length=80)
    loinc_code: str | None = Field(default=None, max_length=40)
    specimen_quantity: str | None = Field(default=None, max_length=80)
    container: str | None = Field(default=None, max_length=80)
    preparation_instructions: str | None = None
    expected_tat_minutes: int | None = Field(default=None, ge=1)
    version: int = Field(ge=1)


class LabTestResponse(BaseModel):
    id: UUID
    hospital_id: UUID
    code: str
    name: str
    category: str
    specimen_type: str | None = None
    department_id: UUID | None = None
    loinc_code: str | None = None
    specimen_quantity: str | None = None
    container: str | None = None
    preparation_instructions: str | None = None
    expected_tat_minutes: int | None = None
    service_id: UUID | None = None
    status: str
    version: int


class LabProfileRequest(BaseModel):
    code: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=180)
    category: str = Field(default="PANEL", max_length=60)
    department_id: UUID | None = None
    loinc_code: str | None = Field(default=None, max_length=40)
    specimen_type: str | None = Field(default=None, max_length=80)
    service_id: UUID | None = None
    test_ids: list[UUID] = Field(default_factory=list)


class LabProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    category: str | None = Field(default=None, max_length=60)
    loinc_code: str | None = Field(default=None, max_length=40)
    specimen_type: str | None = Field(default=None, max_length=80)
    test_ids: list[UUID] | None = None
    version: int = Field(ge=1)


class LabProfileResponse(BaseModel):
    id: UUID
    hospital_id: UUID
    code: str
    name: str
    category: str
    department_id: UUID | None = None
    loinc_code: str | None = None
    specimen_type: str | None = None
    service_id: UUID | None = None
    status: str
    version: int


class LabParameterRequest(BaseModel):
    lab_test_id: UUID
    code: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=160)
    data_type: str = Field(default="NUMERIC", max_length=20)
    unit: str | None = Field(default=None, max_length=40)
    decimal_precision: int | None = Field(default=None, ge=0, le=10)
    delta_check_pct: float | None = Field(default=None, ge=0, le=100)


class UpdateLabParameterRequest(BaseModel):
    delta_check_pct: float | None = Field(default=None, ge=0, le=100)


class LabParameterResponse(BaseModel):
    id: UUID
    lab_test_id: UUID
    code: str
    name: str
    data_type: str
    unit: str | None = None
    decimal_precision: int | None = None
    delta_check_pct: float | None = None
    status: str
    version: int


class ReferenceRangeRequest(BaseModel):
    parameter_id: UUID
    effective_from: date
    effective_to: date | None = None
    age_min_days: int | None = Field(default=None, ge=0)
    age_max_days: int | None = Field(default=None, ge=0)
    sex: str | None = Field(default=None, max_length=10)
    low_value: float | None = None
    high_value: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None


class ReferenceRangeResponse(BaseModel):
    id: UUID
    parameter_id: UUID
    effective_from: date
    effective_to: date | None = None
    age_min_days: int | None = None
    age_max_days: int | None = None
    sex: str | None = None
    low_value: float | None = None
    high_value: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None
    version: int


class LabImportRequest(BaseModel):
    department_id: UUID
    source_label: str = Field(min_length=1, max_length=160)
    payload: list[dict[str, Any]] = Field(min_length=1, max_length=200)


class LabImportDecisionRequest(BaseModel):
    version: int = Field(ge=1)
    note: str = Field(min_length=1, max_length=1000)


class LabImportResponse(BaseModel):
    id: UUID
    hospital_id: UUID
    department_id: UUID
    source_label: str
    payload: list[dict[str, Any]]
    status: str
    staged_by: UUID
    approved_by: UUID | None = None
    approval_note: str | None = None
    version: int


def service(
    session: Session = Depends(get_db),  # noqa: B008
    audit: AuditWriter = Depends(get_audit_writer),  # noqa: B008
) -> LabCatalogueService:
    return LabCatalogueService(PgLabCatalogueRepository(session), audit)


def errors[T](fn: Callable[[], T]) -> T:
    try:
        return fn()
    except ValueError as e:
        raise AppError("VALIDATION_ERROR", str(e), 422) from e
    except (NotFoundError, ConflictError, AuthorizationError) as e:
        code = (
            "FORBIDDEN"
            if isinstance(e, AuthorizationError)
            else ("NOT_FOUND" if isinstance(e, NotFoundError) else "CONFLICT")
        )
        status = 403 if code == "FORBIDDEN" else (404 if code == "NOT_FOUND" else 409)
        raise AppError(code, str(e), status) from e


def out_test(t: LabTest) -> LabTestResponse:
    return LabTestResponse(
        id=t.id,
        hospital_id=t.hospital_id,
        code=t.code,
        name=t.name,
        category=t.category.value,
        specimen_type=t.specimen_type,
        department_id=t.department_id,
        loinc_code=t.loinc_code,
        specimen_quantity=t.specimen_quantity,
        container=t.container,
        preparation_instructions=t.preparation_instructions,
        expected_tat_minutes=t.expected_tat_minutes,
        service_id=t.service_id,
        status=t.status.value,
        version=t.version,
    )


def out_profile(p: LabProfile) -> LabProfileResponse:
    return LabProfileResponse(
        id=p.id,
        hospital_id=p.hospital_id,
        code=p.code,
        name=p.name,
        category=p.category.value,
        department_id=p.department_id,
        loinc_code=p.loinc_code,
        specimen_type=p.specimen_type,
        service_id=p.service_id,
        status=p.status.value,
        version=p.version,
    )


def out_parameter(p: LabParameter) -> LabParameterResponse:
    return LabParameterResponse(
        id=p.id,
        lab_test_id=p.lab_test_id,
        code=p.code,
        name=p.name,
        data_type=p.data_type.value,
        unit=p.unit,
        decimal_precision=p.decimal_precision,
        delta_check_pct=p.delta_check_pct,
        status=p.status.value,
        version=p.version,
    )


def out_range(r: ReferenceRange) -> ReferenceRangeResponse:
    return ReferenceRangeResponse(
        id=r.id,
        parameter_id=r.parameter_id,
        effective_from=r.effective_from,
        effective_to=r.effective_to,
        age_min_days=r.age_min_days,
        age_max_days=r.age_max_days,
        sex=r.sex,
        low_value=r.low_value,
        high_value=r.high_value,
        critical_low=r.critical_low,
        critical_high=r.critical_high,
        version=r.version,
    )


def out_import(record: LabCatalogueImport) -> LabImportResponse:
    return LabImportResponse(
        id=record.id,
        hospital_id=record.hospital_id,
        department_id=record.department_id,
        source_label=record.source_label,
        payload=record.payload,
        status=record.status.value,
        staged_by=record.staged_by,
        approved_by=record.approved_by,
        approval_note=record.approval_note,
        version=record.version,
    )


@router.get("/tests", response_model=list[LabTestResponse])
def list_tests(
    current: CurrentUser = Depends(require_permissions("lab:catalogue_read")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
    q: str | None = Query(default=None, max_length=100),
    status: str | None = None,
    category: str | None = None,
) -> list[LabTestResponse]:
    return [
        out_test(x)
        for x in svc.list_tests(current.to_actor(), query=q, status=status, category=category)
    ]


@router.post("/tests", response_model=LabTestResponse, status_code=201)
def create_test(
    payload: LabTestRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_manage")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabTestResponse:
    return errors(
        lambda: out_test(svc.create_test(CreateLabTest(**payload.model_dump()), current.to_actor()))
    )  # noqa: E501


@router.patch("/tests/{lab_test_id}", response_model=LabTestResponse)
def update_test(
    lab_test_id: UUID,
    payload: LabTestUpdateRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_manage")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabTestResponse:
    data = payload.model_dump(exclude={"version"})
    return errors(
        lambda: out_test(
            svc.update_test(
                UpdateLabTest(lab_test_id=lab_test_id, expected_version=payload.version, **data),
                current.to_actor(),
            )
        )
    )


@router.post("/tests/{lab_test_id}/deactivate", response_model=LabTestResponse)
def deactivate_test(
    lab_test_id: UUID,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_manage")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabTestResponse:
    return errors(lambda: out_test(svc.deactivate_test(lab_test_id, current.to_actor())))


@router.get("/profiles", response_model=list[LabProfileResponse])
def list_profiles(
    current: CurrentUser = Depends(require_permissions("lab:catalogue_read")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
    q: str | None = Query(default=None, max_length=100),
    status: str | None = None,
) -> list[LabProfileResponse]:
    return [out_profile(x) for x in svc.list_profiles(current.to_actor(), query=q, status=status)]


@router.post("/profiles", response_model=LabProfileResponse, status_code=201)
def create_profile(
    payload: LabProfileRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_manage")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabProfileResponse:
    data = payload.model_dump()
    data["test_ids"] = tuple(payload.test_ids)
    return errors(
        lambda: out_profile(svc.create_profile(CreateLabProfile(**data), current.to_actor()))
    )


@router.patch("/profiles/{lab_profile_id}", response_model=LabProfileResponse)
def update_profile(
    lab_profile_id: UUID,
    payload: LabProfileUpdateRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_manage")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabProfileResponse:
    data = payload.model_dump(exclude={"version", "test_ids"}, exclude_unset=True)
    test_ids = (
        tuple(payload.test_ids)
        if payload.test_ids is not None and "test_ids" in payload.model_fields_set
        else None  # noqa: E501
    )
    return errors(
        lambda: out_profile(
            svc.update_profile(
                UpdateLabProfile(
                    lab_profile_id=lab_profile_id,
                    expected_version=payload.version,
                    test_ids=test_ids,
                    **data,
                ),
                current.to_actor(),
            )
        )
    )


@router.get("/parameters", response_model=list[LabParameterResponse])
def list_parameters(
    current: CurrentUser = Depends(require_permissions("lab:catalogue_read")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
    lab_test_id: UUID | None = None,
) -> list[LabParameterResponse]:
    return [
        out_parameter(x) for x in svc.list_parameters(current.to_actor(), lab_test_id=lab_test_id)
    ]  # noqa: E501


@router.post("/parameters", response_model=LabParameterResponse, status_code=201)
def create_parameter(
    payload: LabParameterRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_manage")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabParameterResponse:
    return errors(
        lambda: out_parameter(
            svc.create_parameter(CreateLabParameter(**payload.model_dump()), current.to_actor())
        )
    )


@router.patch("/parameters/{parameter_id}", response_model=LabParameterResponse)
def update_parameter(
    parameter_id: UUID,
    payload: UpdateLabParameterRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_manage")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabParameterResponse:
    return errors(
        lambda: out_parameter(
            svc.update_parameter(UpdateLabParameter(**payload.model_dump()), current.to_actor())
        )
    )


@router.get("/reference-ranges", response_model=list[ReferenceRangeResponse])
def list_reference_ranges(
    current: CurrentUser = Depends(require_permissions("lab:catalogue_read")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
    parameter_id: UUID = Query(...),  # noqa: B008
    on_date: date | None = None,
    age_days: int | None = Query(default=None, ge=0),
    sex: str | None = None,
) -> list[ReferenceRangeResponse]:
    return [
        out_range(x)
        for x in svc.effective_ranges(
            current.to_actor(),
            parameter_id=parameter_id,
            on_date=on_date or date.today(),
            age_days=age_days,
            sex=sex,
        )
    ]


@router.post("/reference-ranges", response_model=ReferenceRangeResponse, status_code=201)
def create_reference_range(
    payload: ReferenceRangeRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_manage")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> ReferenceRangeResponse:
    return errors(
        lambda: out_range(
            svc.create_reference_range(
                CreateReferenceRange(**payload.model_dump()), current.to_actor()
            )
        )
    )


@router.get("/imports", response_model=list[LabImportResponse])
def list_imports(
    current: CurrentUser = Depends(require_permissions("lab:catalogue_read")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> list[LabImportResponse]:
    return [out_import(x) for x in svc.list_imports(current.to_actor())]


@router.post("/imports", response_model=LabImportResponse, status_code=201)
def stage_import(
    payload: LabImportRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_manage")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabImportResponse:
    return errors(
        lambda: out_import(
            svc.stage_import(StageLabImport(**payload.model_dump()), current.to_actor())
        )
    )


@router.post("/imports/{import_id}/approve", response_model=LabImportResponse)
def approve_import(
    import_id: UUID,
    payload: LabImportDecisionRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_approve")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabImportResponse:
    return errors(
        lambda: out_import(
            svc.approve_import(
                import_id,
                current.to_actor(),
                approval_note=payload.note,
                expected_version=payload.version,
            )
        )
    )


@router.post("/imports/{import_id}/reject", response_model=LabImportResponse)
def reject_import(
    import_id: UUID,
    payload: LabImportDecisionRequest,
    current: CurrentUser = Depends(require_permissions("lab:catalogue_approve")),  # noqa: B008
    svc: LabCatalogueService = Depends(service),  # noqa: B008
) -> LabImportResponse:
    return errors(
        lambda: out_import(
            svc.reject_import(
                import_id,
                current.to_actor(),
                reason=payload.note,
                expected_version=payload.version,
            )
        )
    )
