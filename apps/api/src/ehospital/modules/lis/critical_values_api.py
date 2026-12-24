"""HTTP API for laboratory critical values (Phase 3.5, LAB-001)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.shared.audit import AuditEvent, AuditWriter
from ehospital.shared.correlation import get_correlation_id

from .critical_alerts_application import CriticalAlertService
from .critical_alerts_infrastructure import (
    PgAlertDeliveryRepository,
    PgLabNotificationRepository,
    PgRecipientLookup,
)
from .critical_values_application import (
    CreateLabCriticalValue,
    LabCriticalValueService,
)
from .critical_values_domain import LabCriticalValue
from .critical_values_infrastructure import PgLabCriticalValueRepository

router = APIRouter(prefix="/api/v1/lab", tags=["laboratory critical values"])


def _svc(db: Session) -> LabCriticalValueService:
    return LabCriticalValueService(PgLabCriticalValueRepository(db))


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
            entity_type="lab_critical_value",
            entity_id=entity_id,
            before=before,
            after=after,
            reason=reason,
            correlation_id=get_correlation_id(),
            hospital_id=hospital_id,
            branch_id=branch_id,
        )
    )


class LabCriticalValueOut(BaseModel):
    critical_value_id: UUID
    lab_result_id: UUID
    lab_order_item_id: UUID
    hospital_id: UUID
    branch_id: UUID
    parameter_id: UUID
    value_numeric: float | None
    value_text: str | None
    unit: str | None
    status: str
    acknowledged_by: UUID | None
    acknowledged_at: datetime | None
    acknowledged_note: str | None
    resolved_by: UUID | None
    resolved_at: datetime | None
    resolved_note: str | None
    version: int


def _to_out(v: LabCriticalValue) -> LabCriticalValueOut:
    return LabCriticalValueOut(
        critical_value_id=v.critical_value_id,
        lab_result_id=v.lab_result_id,
        lab_order_item_id=v.lab_order_item_id,
        hospital_id=v.hospital_id,
        branch_id=v.branch_id,
        parameter_id=v.parameter_id,
        value_numeric=v.value_numeric,
        value_text=v.value_text,
        unit=v.unit,
        status=v.status,
        acknowledged_by=v.acknowledged_by,
        acknowledged_at=v.acknowledged_at,
        acknowledged_note=v.acknowledged_note,
        resolved_by=v.resolved_by,
        resolved_at=v.resolved_at,
        resolved_note=v.resolved_note,
        version=v.version,
    )


class AcknowledgeBody(BaseModel):
    version: int = Field(ge=1)
    acknowledged_note: str | None = None


@router.post("/critical", response_model=LabCriticalValueOut, status_code=201)
def create_critical_value(
    lab_result_id: UUID,
    lab_order_item_id: UUID,
    parameter_id: UUID,
    value_numeric: float | None = None,
    value_text: str | None = None,
    unit: str | None = None,
    user: CurrentUser = Depends(require_permissions("lab:critical_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> LabCriticalValueOut:
    svc = _svc(db)
    value = svc.create(
        CreateLabCriticalValue(
            lab_result_id=lab_result_id,
            lab_order_item_id=lab_order_item_id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
            parameter_id=parameter_id,
            value_numeric=value_numeric,
            value_text=value_text,
            unit=unit,
        )
    )
    CriticalAlertService(
        deliveries=PgAlertDeliveryRepository(db),
        notifications=PgLabNotificationRepository(db),
        recipients=PgRecipientLookup(db),
        critical_repo=PgLabCriticalValueRepository(db),
    ).dispatch_critical(value, actor_id=user.user_id)
    _append_audit(
        audit,
        action="lab:critical:create",
        entity_id=value.critical_value_id,
        before=None,
        after={
            "status": value.status,
            "version": value.version,
            "parameter_id": str(value.parameter_id),
        },
        reason=None,
        actor=user.user_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
    )
    db.commit()
    return _to_out(value)


@router.get("/critical/unacknowledged", response_model=list[LabCriticalValueOut])
def list_unacknowledged_critical_values(
    user: CurrentUser = Depends(require_permissions("lab:critical_read")),
    db: Session = Depends(get_db),
) -> list[LabCriticalValueOut]:
    svc = _svc(db)
    values = svc.list_unacknowledged(hospital_id=user.hospital_id, branch_id=user.branch_id)
    return [_to_out(v) for v in values]


@router.get("/critical/{critical_value_id}", response_model=LabCriticalValueOut)
def get_critical_value(
    critical_value_id: UUID,
    user: CurrentUser = Depends(require_permissions("lab:critical_read")),
    db: Session = Depends(get_db),
) -> LabCriticalValueOut:
    svc = _svc(db)
    value = svc.get(
        critical_value_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
    )
    return _to_out(value)


@router.post("/critical/{critical_value_id}/acknowledge", response_model=LabCriticalValueOut)
def acknowledge_critical_value(
    critical_value_id: UUID,
    body: AcknowledgeBody,
    user: CurrentUser = Depends(require_permissions("lab:critical_acknowledge")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> LabCriticalValueOut:
    svc = _svc(db)
    value = svc.acknowledge(
        critical_value_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        acknowledged_by=user.user_id,
        acknowledged_note=body.acknowledged_note,
    )
    _append_audit(
        audit,
        action="lab:critical:acknowledge",
        entity_id=value.critical_value_id,
        before={"status": "UNACKNOWLEDGED", "version": body.version},
        after={
            "status": value.status,
            "version": value.version,
            "acknowledged_by": str(value.acknowledged_by),
        },
        reason=body.acknowledged_note,
        actor=user.user_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
    )
    db.commit()
    return _to_out(value)


class ResolveBody(BaseModel):
    version: int = Field(ge=1)
    resolved_note: str | None = None


@router.post("/critical/{critical_value_id}/resolve", response_model=LabCriticalValueOut)
def resolve_critical_value(
    critical_value_id: UUID,
    body: ResolveBody,
    user: CurrentUser = Depends(require_permissions("lab:critical_acknowledge")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> LabCriticalValueOut:
    svc = _svc(db)
    value = svc.resolve(
        critical_value_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        resolved_by=user.user_id,
        resolved_note=body.resolved_note,
    )
    _append_audit(
        audit,
        action="lab:critical:resolve",
        entity_id=value.critical_value_id,
        before={"status": "ACKNOWLEDGED", "version": body.version},
        after={
            "status": value.status,
            "version": value.version,
            "resolved_by": str(value.resolved_by),
        },
        reason=body.resolved_note,
        actor=user.user_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
    )
    db.commit()
    return _to_out(value)
