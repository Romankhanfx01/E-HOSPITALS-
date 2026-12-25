"""HTTP API for Phase 5 Radiology (RAD-001…005)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.shared.audit import AuditWriter

from .application import RadiologyService
from .infrastructure import PgRadiologyRepository

router = APIRouter(prefix="/api/v1/radiology", tags=["radiology"])


def _svc(db: Session, audit: AuditWriter) -> RadiologyService:
    return RadiologyService(PgRadiologyRepository(db), audit)


class CreateRequest(BaseModel):
    patient_id: UUID
    doctor_id: UUID | None = None
    test_type: str = Field(min_length=1, max_length=32)
    test_name: str = Field(min_length=1, max_length=255)


class ReportRequest(BaseModel):
    report_text: str = Field(min_length=1, max_length=10000)
    expected_version: int = Field(ge=1)


class VersionedRequest(BaseModel):
    expected_version: int = Field(ge=1)


class ListQuery(BaseModel):
    branch_id: UUID | None = None
    patient_id: UUID | None = None
    search: str | None = None
    status: str | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=50, ge=1, le=200)


@router.get("/records")
def list_records(
    q: ListQuery = Depends(),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("radiology:read")),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    branch_id = q.branch_id or user.branch_id
    items, total = _svc(db, audit).list(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        patient_id=q.patient_id,
        search=q.search,
        status=q.status,
        offset=q.offset,
        limit=q.limit,
    )
    return {"items": items, "total": total}


@router.post("/records", status_code=201)
def create_record(
    body: CreateRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("radiology:manage")),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    return _svc(db, audit).create(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        patient_id=body.patient_id,
        doctor_id=body.doctor_id,
        test_type=body.test_type,
        test_name=body.test_name,
        created_by=user.user_id,
    )


@router.get("/records/{radiology_id}")
def get_record(
    radiology_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("radiology:read")),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    return _svc(db, audit).get(radiology_id, hospital_id=user.hospital_id)


@router.post("/records/{radiology_id}/report")
def report(
    radiology_id: UUID,
    body: ReportRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("radiology:report")),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    return _svc(db, audit).report(
        radiology_id,
        hospital_id=user.hospital_id,
        report_text=body.report_text,
        expected_version=body.expected_version,
        updated_by=user.user_id,
    )


@router.post("/records/{radiology_id}/refund")
def refund(
    radiology_id: UUID,
    body: VersionedRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("radiology:refund")),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    return _svc(db, audit).refund(
        radiology_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        updated_by=user.user_id,
    )


@router.post("/records/{radiology_id}/delete")
def delete(
    radiology_id: UUID,
    body: VersionedRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("radiology:manage")),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    deleted = _svc(db, audit).delete(
        radiology_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        deleted_by=user.user_id,
    )
    return {"deleted": True, "radiology_id": str(radiology_id), "version": deleted["version"]}
