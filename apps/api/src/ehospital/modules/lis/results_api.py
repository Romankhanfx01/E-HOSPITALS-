"""HTTP API for laboratory results (Phase 3.4, LAB-001)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.shared.audit import AuditWriter

from .results_application import EnterLabResult, LabResultService
from .results_domain import LabResult, LabResultItem
from .results_infrastructure import PgLabResultRepository

router = APIRouter(prefix="/api/v1/lab", tags=["laboratory results"])


def _svc(db: Session) -> LabResultService:
    return LabResultService(PgLabResultRepository(db))


class LabResultItemOut(BaseModel):
    result_item_id: UUID
    parameter_id: UUID
    value_numeric: float | None
    value_text: str | None
    unit: str | None
    abnormal_flag: str | None
    comment: str | None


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
        items=[
            LabResultItemOut(
                result_item_id=it.result_item_id,
                parameter_id=it.parameter_id,
                value_numeric=it.value_numeric,
                value_text=it.value_text,
                unit=it.unit,
                abnormal_flag=it.abnormal_flag,
                comment=it.comment,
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


@router.post("/results", response_model=LabResultOut, status_code=201)
def enter_result(
    body: EnterLabResultRequest,
    user: CurrentUser = Depends(require_permissions("lab:result_enter")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> LabResultOut:
    svc = _svc(db)
    result = svc.enter(
        EnterLabResult(
            lab_order_item_id=body.lab_order_item_id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
            entered_by=user.user_id,
            items=[
                LabResultItem(
                    result_item_id=UUID(int=0),  # placeholder, replaced in repo
                    lab_result_id=UUID(int=0),  # placeholder, replaced in repo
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
) -> LabResultOut:
    svc = _svc(db)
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
) -> LabResultOut:
    svc = _svc(db)
    result = svc.amend(
        result_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        items=[
            LabResultItem(
                result_item_id=UUID(int=0),
                lab_result_id=UUID(int=0),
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
