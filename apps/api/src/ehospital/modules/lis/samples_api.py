"""HTTP API for laboratory samples (Phase 3.3, LAB-001)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.shared.audit import AuditWriter

from .samples_application import CreateLabSample, LabSampleService
from .samples_domain import LabSample
from .samples_infrastructure import PgLabSampleRepository

router = APIRouter(prefix="/api/v1/lab", tags=["laboratory samples"])


def _svc(db: Session) -> LabSampleService:
    return LabSampleService(PgLabSampleRepository(db))


class LabSampleOut(BaseModel):
    sample_id: UUID
    lab_order_item_id: UUID
    barcode: str
    specimen_type: str
    status: str
    version: int


def _to_out(s: LabSample) -> LabSampleOut:
    return LabSampleOut(
        sample_id=s.sample_id,
        lab_order_item_id=s.lab_order_item_id,
        barcode=s.barcode,
        specimen_type=s.specimen_type,
        status=s.status,
        version=s.version,
    )


class CreateLabSampleRequest(BaseModel):
    lab_order_item_id: UUID
    barcode: str
    specimen_type: str


@router.post("/samples", response_model=LabSampleOut, status_code=201)
def create_sample(
    body: CreateLabSampleRequest,
    user: CurrentUser = Depends(require_permissions("lab:sample_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> LabSampleOut:
    svc = _svc(db)
    sample = svc.create(
        CreateLabSample(
            lab_order_item_id=body.lab_order_item_id,
            barcode=body.barcode,
            specimen_type=body.specimen_type,
        ),
        actor_id=user.user_id,
    )
    db.commit()
    return _to_out(sample)


@router.get("/samples/{sample_id}", response_model=LabSampleOut)
def get_sample(
    sample_id: UUID,
    user: CurrentUser = Depends(require_permissions("lab:sample_read")),
    db: Session = Depends(get_db),
) -> LabSampleOut:
    svc = _svc(db)
    sample = svc.get(sample_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
    return _to_out(sample)


class VersionBody(BaseModel):
    version: int = Field(ge=1)


@router.post("/samples/{sample_id}/receive", response_model=LabSampleOut)
def receive_sample(
    sample_id: UUID,
    body: VersionBody,
    user: CurrentUser = Depends(require_permissions("lab:sample_manage")),
    db: Session = Depends(get_db),
) -> LabSampleOut:
    svc = _svc(db)
    sample = svc.receive(
        sample_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        actor_id=user.user_id,
    )
    db.commit()
    return _to_out(sample)


class RejectBody(BaseModel):
    version: int = Field(ge=1)
    reason: str


@router.post("/samples/{sample_id}/reject", response_model=LabSampleOut)
def reject_sample(
    sample_id: UUID,
    body: RejectBody,
    user: CurrentUser = Depends(require_permissions("lab:sample_manage")),
    db: Session = Depends(get_db),
) -> LabSampleOut:
    svc = _svc(db)
    sample = svc.reject(
        sample_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        reason=body.reason,
        actor_id=user.user_id,
    )
    db.commit()
    return _to_out(sample)


class RecollectBody(BaseModel):
    version: int = Field(ge=1)
    new_barcode: str


@router.post("/samples/{sample_id}/recollect", response_model=LabSampleOut, status_code=201)
def recollect_sample(
    sample_id: UUID,
    body: RecollectBody,
    user: CurrentUser = Depends(require_permissions("lab:sample_manage")),
    db: Session = Depends(get_db),
) -> LabSampleOut:
    svc = _svc(db)
    sample = svc.recollect(
        sample_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        new_barcode=body.new_barcode,
        actor_id=user.user_id,
    )
    db.commit()
    return _to_out(sample)
