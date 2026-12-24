"""HTTP API for critical-value alert deliveries, notifications and escalation (LAB-007, LAB-008)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_db
from ehospital.modules.organization.api.dependencies import require_permissions

from .critical_alerts_application import CriticalAlertService
from .critical_alerts_domain import AlertDelivery, LabNotification
from .critical_alerts_infrastructure import (
    PgAlertDeliveryRepository,
    PgLabNotificationRepository,
    PgRecipientLookup,
)
from .critical_values_api import LabCriticalValueOut
from .critical_values_api import _to_out as _critical_to_out
from .critical_values_infrastructure import PgLabCriticalValueRepository

router = APIRouter(prefix="/api/v1/lab", tags=["laboratory critical alerts"])


def _svc(db: Session) -> CriticalAlertService:
    critical_repo = PgLabCriticalValueRepository(db)
    return CriticalAlertService(
        deliveries=PgAlertDeliveryRepository(db),
        notifications=PgLabNotificationRepository(db),
        recipients=PgRecipientLookup(db),
        critical_repo=critical_repo,
    )


class AlertDeliveryOut(BaseModel):
    alert_delivery_id: UUID
    critical_value_id: UUID
    hospital_id: UUID
    branch_id: UUID
    channel: str
    recipient_user_id: UUID | None
    recipient_name: str | None
    recipient_contact: str | None
    status: str
    delivered_at: datetime
    detail: str | None


def _delivery_to_out(d: AlertDelivery) -> AlertDeliveryOut:
    return AlertDeliveryOut(
        alert_delivery_id=d.alert_delivery_id,
        critical_value_id=d.critical_value_id,
        hospital_id=d.hospital_id,
        branch_id=d.branch_id,
        channel=d.channel,
        recipient_user_id=d.recipient_user_id,
        recipient_name=d.recipient_name,
        recipient_contact=d.recipient_contact,
        status=d.status,
        delivered_at=d.delivered_at,
        detail=d.detail,
    )


class LabNotificationOut(BaseModel):
    notification_id: UUID
    hospital_id: UUID
    branch_id: UUID
    recipient_user_id: UUID
    kind: str
    entity_type: str
    entity_id: UUID
    title: str
    body: str
    acknowledged_by: UUID | None
    acknowledged_at: datetime | None
    created_at: datetime | None


def _notification_to_out(n: LabNotification) -> LabNotificationOut:
    return LabNotificationOut(
        notification_id=n.notification_id,
        hospital_id=n.hospital_id,
        branch_id=n.branch_id,
        recipient_user_id=n.recipient_user_id,
        kind=n.kind,
        entity_type=n.entity_type,
        entity_id=n.entity_id,
        title=n.title,
        body=n.body,
        acknowledged_by=n.acknowledged_by,
        acknowledged_at=n.acknowledged_at,
        created_at=n.created_at,
    )


@router.get("/critical/escalations", response_model=list[LabCriticalValueOut])
def list_escalations(
    user: CurrentUser = Depends(require_permissions("lab:critical_escalation_read")),
    db: Session = Depends(get_db),
) -> list[LabCriticalValueOut]:
    """Unacknowledged critical values requiring escalation review."""
    values = _svc(db).escalations(hospital_id=user.hospital_id, branch_id=user.branch_id)
    return [_critical_to_out(v) for v in values]


@router.get("/critical/{critical_value_id}/deliveries", response_model=list[AlertDeliveryOut])
def list_critical_deliveries(
    critical_value_id: UUID,
    user: CurrentUser = Depends(require_permissions("lab:critical_read")),
    db: Session = Depends(get_db),
) -> list[AlertDeliveryOut]:
    deliveries = _svc(db).list_deliveries(
        critical_value_id, hospital_id=user.hospital_id, branch_id=user.branch_id
    )
    return [_delivery_to_out(d) for d in deliveries]


@router.get("/notifications", response_model=list[LabNotificationOut])
def list_notifications(
    user: CurrentUser = Depends(require_permissions("lab:notification_read")),
    db: Session = Depends(get_db),
) -> list[LabNotificationOut]:
    notifications = _svc(db).list_notifications(
        hospital_id=user.hospital_id, branch_id=user.branch_id, recipient_user_id=user.user_id
    )
    return [_notification_to_out(n) for n in notifications]


@router.post("/notifications/{notification_id}/acknowledge", response_model=LabNotificationOut)
def acknowledge_notification(
    notification_id: UUID,
    user: CurrentUser = Depends(require_permissions("lab:notification_read")),
    db: Session = Depends(get_db),
) -> LabNotificationOut:
    notification = _svc(db).acknowledge_notification(
        notification_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
    )
    db.commit()
    return _notification_to_out(notification)
