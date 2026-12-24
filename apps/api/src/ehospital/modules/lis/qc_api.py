"""HTTP API for laboratory quality control (Phase 3.6, LAB-010)."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.shared.audit import AuditEvent, AuditWriter
from ehospital.shared.correlation import get_correlation_id

from .qc_application import QcRecordService, RecordQcRun
from .qc_domain import QcRecord
from .qc_infrastructure import PgQcRecordRepository

router = APIRouter(prefix="/api/v1/lab", tags=["laboratory quality control"])


def _svc(db: Session) -> QcRecordService:
    return QcRecordService(PgQcRecordRepository(db))


def _append_audit(
    audit: AuditWriter,
    *,
    action: str,
    entity_id: UUID,
    before: dict[str, object] | None,
    after: dict[str, object],
    reason: str | None,
    actor: UUID,
    hospital_id: UUID,
    branch_id: UUID,
) -> None:
    audit.append(
        AuditEvent(
            actor=str(actor),
            action=action,
            entity_type="lab_qc_record",
            entity_id=entity_id,
            before=before,
            after=after,
            reason=reason,
            correlation_id=get_correlation_id(),
            hospital_id=hospital_id,
            branch_id=branch_id,
        )
    )


class QcRecordOut(BaseModel):
    qc_record_id: UUID
    lab_test_id: UUID
    hospital_id: UUID
    branch_id: UUID
    analyzer_code: str
    control_lot: str
    qc_date: date
    expected_value: float
    accepted_min: float
    accepted_max: float
    observed_value: float
    status: str
    resolution_note: str | None
    resolved_by: UUID | None
    resolved_at: datetime | None
    override_reason: str | None
    overridden_by: UUID | None
    overridden_at: datetime | None
    version: int


def _to_out(record: QcRecord) -> QcRecordOut:
    return QcRecordOut(
        qc_record_id=record.qc_record_id,
        lab_test_id=record.lab_test_id,
        hospital_id=record.hospital_id,
        branch_id=record.branch_id,
        analyzer_code=record.analyzer_code,
        control_lot=record.control_lot,
        qc_date=record.qc_date,
        expected_value=record.expected_value,
        accepted_min=record.accepted_min,
        accepted_max=record.accepted_max,
        observed_value=record.observed_value,
        status=record.status,
        resolution_note=record.resolution_note,
        resolved_by=record.resolved_by,
        resolved_at=record.resolved_at,
        override_reason=record.override_reason,
        overridden_by=record.overridden_by,
        overridden_at=record.overridden_at,
        version=record.version,
    )


class RecordQcBody(BaseModel):
    lab_test_id: UUID
    analyzer_code: str = Field(min_length=1, max_length=64)
    control_lot: str = Field(min_length=1, max_length=64)
    qc_date: date
    expected_value: float
    accepted_min: float
    accepted_max: float
    observed_value: float


@router.post("/qc", response_model=QcRecordOut, status_code=201)
def record_qc_run(
    body: RecordQcBody,
    user: CurrentUser = Depends(require_permissions("lab:qc_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> QcRecordOut:
    record = _svc(db).record(
        RecordQcRun(
            lab_test_id=body.lab_test_id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
            analyzer_code=body.analyzer_code,
            control_lot=body.control_lot,
            qc_date=body.qc_date,
            expected_value=body.expected_value,
            accepted_min=body.accepted_min,
            accepted_max=body.accepted_max,
            observed_value=body.observed_value,
        )
    )
    _append_audit(
        audit,
        action="lab:qc:record",
        entity_id=record.qc_record_id,
        before=None,
        after={
            "lab_test_id": str(record.lab_test_id),
            "analyzer_code": record.analyzer_code,
            "qc_date": str(record.qc_date),
            "status": record.status,
            "observed_value": record.observed_value,
            "version": record.version,
        },
        reason=None,
        actor=user.user_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
    )
    db.commit()
    return _to_out(record)


@router.get("/qc", response_model=list[QcRecordOut])
def list_qc_records(
    lab_test_id: UUID | None = None,
    user: CurrentUser = Depends(require_permissions("lab:qc_read")),
    db: Session = Depends(get_db),
) -> list[QcRecordOut]:
    svc = _svc(db)
    records = (
        svc.list_for_test(lab_test_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
        if lab_test_id is not None
        else svc.list_all(hospital_id=user.hospital_id, branch_id=user.branch_id)
    )
    return [_to_out(r) for r in records]


@router.get("/qc/{qc_record_id}", response_model=QcRecordOut)
def get_qc_record(
    qc_record_id: UUID,
    user: CurrentUser = Depends(require_permissions("lab:qc_read")),
    db: Session = Depends(get_db),
) -> QcRecordOut:
    return _to_out(
        _svc(db).get(qc_record_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
    )


class ResolveBody(BaseModel):
    version: int = Field(ge=1)
    resolution_note: str = Field(min_length=1)


@router.post("/qc/{qc_record_id}/resolve", response_model=QcRecordOut)
def resolve_qc_record(
    qc_record_id: UUID,
    body: ResolveBody,
    user: CurrentUser = Depends(require_permissions("lab:qc_resolve")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> QcRecordOut:
    record = _svc(db).resolve(
        qc_record_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        resolved_by=user.user_id,
        resolution_note=body.resolution_note,
    )
    _append_audit(
        audit,
        action="lab:qc:resolve",
        entity_id=record.qc_record_id,
        before={"status": "OUT_OF_RANGE", "version": body.version},
        after={
            "status": record.status,
            "version": record.version,
            "resolved_by": str(record.resolved_by),
        },
        reason=record.resolution_note,
        actor=user.user_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
    )
    db.commit()
    return _to_out(record)


class OverrideBody(BaseModel):
    version: int = Field(ge=1)
    override_reason: str = Field(min_length=1)


@router.post("/qc/{qc_record_id}/override", response_model=QcRecordOut)
def override_qc_record(
    qc_record_id: UUID,
    body: OverrideBody,
    user: CurrentUser = Depends(require_permissions("lab:qc_override")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> QcRecordOut:
    record = _svc(db).override(
        qc_record_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        overridden_by=user.user_id,
        override_reason=body.override_reason,
    )
    _append_audit(
        audit,
        action="lab:qc:override",
        entity_id=record.qc_record_id,
        before={"status": "OUT_OF_RANGE", "version": body.version},
        after={
            "status": record.status,
            "version": record.version,
            "overridden_by": str(record.overridden_by),
        },
        reason=record.override_reason,
        actor=user.user_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
    )
    db.commit()
    return _to_out(record)
