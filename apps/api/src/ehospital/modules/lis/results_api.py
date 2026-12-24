"""HTTP API for laboratory results (Phase 3.4/3.5, LAB-001, LAB-004..LAB-008)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.config import get_settings
from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.shared.audit import AuditWriter

from .lab_events_infrastructure import ResultLifecycle
from .qc_infrastructure import PgQcVerificationGate
from .results_application import EnterLabResult, LabResultService
from .results_domain import LabResult, LabResultItem
from .results_infrastructure import PgLabResultRepository, PgResultContextProvider

router = APIRouter(prefix="/api/v1/lab", tags=["laboratory results"])


def _svc(db: Session, audit: AuditWriter | None = None) -> LabResultService:
    settings = get_settings()
    hooks = (
        ResultLifecycle(
            db=db,
            audit=audit,
            secret_key=settings.secret_key or settings.jwt_secret_key,
        )
        if audit is not None
        else None
    )
    return LabResultService(
        PgLabResultRepository(db),
        PgQcVerificationGate(db),
        PgResultContextProvider(db),
        hooks,
    )


class LabResultItemOut(BaseModel):
    result_item_id: UUID
    parameter_id: UUID
    value_numeric: float | None
    value_text: str | None
    unit: str | None
    abnormal_flag: str | None
    comment: str | None
    reference_range_id: UUID | None = None
    reference_range_low: float | None = None
    reference_range_high: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None
    reference_range_display: str | None = None
    delta_flag: str | None = None
    delta_previous_value: float | None = None
    delta_previous_result_id: UUID | None = None


class LabResultOut(BaseModel):
    lab_result_id: UUID
    lab_order_item_id: UUID
    hospital_id: UUID
    branch_id: UUID
    version_no: int
    status: str
    entered_by: UUID | None
    verified_by: UUID | None
    entered_at: object
    verified_at: object | None
    version: int
    items: list[LabResultItemOut]
    amendment_reason: str | None = None
    amended_from_result_id: UUID | None = None
    ordering_doctor_id: UUID | None = None
    published_at: datetime | None = None


def _to_out(r: LabResult) -> LabResultOut:
    return LabResultOut(
        lab_result_id=r.lab_result_id,
        lab_order_item_id=r.lab_order_item_id,
        hospital_id=r.hospital_id,
        branch_id=r.branch_id,
        version_no=r.version_no,
        status=r.status,
        entered_by=r.entered_by,
        verified_by=r.verified_by,
        entered_at=r.entered_at,
        verified_at=r.verified_at,
        version=r.version,
        amendment_reason=r.amendment_reason,
        amended_from_result_id=r.amended_from_result_id,
        ordering_doctor_id=r.ordering_doctor_id,
        published_at=r.published_at,
        items=[
            LabResultItemOut(
                result_item_id=it.result_item_id,
                parameter_id=it.parameter_id,
                value_numeric=it.value_numeric,
                value_text=it.value_text,
                unit=it.unit,
                abnormal_flag=it.abnormal_flag,
                comment=it.comment,
                reference_range_id=it.reference_range_id,
                reference_range_low=it.reference_range_low,
                reference_range_high=it.reference_range_high,
                critical_low=it.critical_low,
                critical_high=it.critical_high,
                reference_range_display=it.reference_range_display,
                delta_flag=it.delta_flag,
                delta_previous_value=it.delta_previous_value,
                delta_previous_result_id=it.delta_previous_result_id,
            )
            for it in r.items
        ],
    )


class ResultItemRequest(BaseModel):
    parameter_id: UUID
    value_numeric: float | None = None
    value_text: str | None = None
    unit: str | None = None
    abnormal_flag: str | None = None
    comment: str | None = None


class EnterLabResultRequest(BaseModel):
    lab_order_item_id: UUID
    items: list[ResultItemRequest] = Field(min_length=1)


class VersionBody(BaseModel):
    version: int = Field(ge=1)


class AmendBody(BaseModel):
    version: int = Field(ge=1)
    items: list[ResultItemRequest] = Field(min_length=1)
    amendment_reason: str = Field(min_length=1, max_length=1000)


@router.post("/results", response_model=LabResultOut, status_code=201)
def enter_result(
    body: EnterLabResultRequest,
    user: CurrentUser = Depends(require_permissions("lab:result_enter")),
    db: Session = Depends(get_db),
) -> LabResultOut:
    svc = _svc(db)
    result = svc.enter(
        EnterLabResult(
            lab_order_item_id=body.lab_order_item_id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
            entered_by=user.user_id,
            items=[
                LabResultItem.create(
                    lab_result_id=UUID(int=0),  # replaced by LabResult.create
                    parameter_id=it.parameter_id,
                    value_numeric=it.value_numeric,
                    value_text=it.value_text,
                    unit=it.unit,
                    abnormal_flag=it.abnormal_flag,
                    comment=it.comment,
                )
                for it in body.items
            ],
        ),
        actor_id=user.user_id,
    )
    db.commit()
    return _to_out(result)


@router.get("/results/{result_id}", response_model=LabResultOut)
def get_result(
    result_id: UUID,
    user: CurrentUser = Depends(require_permissions("lab:result_read")),
    db: Session = Depends(get_db),
) -> LabResultOut:
    svc = _svc(db)
    result = svc.get(result_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
    return _to_out(result)


@router.get("/results", response_model=list[LabResultOut])
def list_results_for_order_item(
    lab_order_item_id: UUID,
    user: CurrentUser = Depends(require_permissions("lab:result_read")),
    db: Session = Depends(get_db),
) -> list[LabResultOut]:
    svc = _svc(db)
    results = svc.list_for_order_item(lab_order_item_id)
    return [_to_out(r) for r in results]


@router.post("/results/{result_id}/submit", response_model=LabResultOut)
def submit_result(
    result_id: UUID,
    body: VersionBody,
    user: CurrentUser = Depends(require_permissions("lab:result_enter")),
    db: Session = Depends(get_db),
) -> LabResultOut:
    svc = _svc(db)
    result = svc.submit(
        result_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        actor_id=user.user_id,
    )
    db.commit()
    return _to_out(result)


@router.post("/results/{result_id}/verify", response_model=LabResultOut)
def verify_result(
    result_id: UUID,
    body: VersionBody,
    user: CurrentUser = Depends(require_permissions("lab:result_verify")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> LabResultOut:
    svc = _svc(db, audit)
    result = svc.verify(
        result_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        verified_by=user.user_id,
    )
    db.commit()
    return _to_out(result)


@router.post("/results/{result_id}/amend", response_model=LabResultOut)
def amend_result(
    result_id: UUID,
    body: AmendBody,
    user: CurrentUser = Depends(require_permissions("lab:result_amend")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> LabResultOut:
    svc = _svc(db, audit)
    result = svc.amend(
        result_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        items=[
            LabResultItem.create(
                lab_result_id=UUID(int=0),  # replaced by LabResult.amend
                parameter_id=it.parameter_id,
                value_numeric=it.value_numeric,
                value_text=it.value_text,
                unit=it.unit,
                abnormal_flag=it.abnormal_flag,
                comment=it.comment,
            )
            for it in body.items
        ],
        actor_id=user.user_id,
        amendment_reason=body.amendment_reason,
    )
    db.commit()
    return _to_out(result)


@router.post("/results/{result_id}/cancel", response_model=LabResultOut)
def cancel_result(
    result_id: UUID,
    body: VersionBody,
    user: CurrentUser = Depends(require_permissions("lab:result_amend")),
    db: Session = Depends(get_db),
) -> LabResultOut:
    svc = _svc(db)
    result = svc.cancel(
        result_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        actor_id=user.user_id,
    )
    db.commit()
    return _to_out(result)
