"""Critical-value alert deliveries and in-app notifications (Phase 3.5, LAB-007/LAB-008)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.shared.errors import ConflictError


class DeliveryChannel(StrEnum):
    IN_APP = "IN_APP"
    SMS = "SMS"
    CALL_LOG = "CALL_LOG"


class DeliveryStatus(StrEnum):
    DELIVERED = "DELIVERED"
    LOGGED = "LOGGED"
    PENDING = "PENDING"
    FAILED = "FAILED"


class NotificationKind(StrEnum):
    CRITICAL_VALUE = "CRITICAL_VALUE"
    AMENDED_REPORT = "AMENDED_REPORT"
    RESULT_PUBLISHED = "RESULT_PUBLISHED"


@dataclass(frozen=True, slots=True)
class AlertDelivery:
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

    @classmethod
    def create(
        cls,
        *,
        critical_value_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        channel: str,
        recipient_user_id: UUID | None,
        recipient_name: str | None,
        recipient_contact: str | None,
        status: str,
        detail: str | None = None,
    ) -> AlertDelivery:
        return cls(
            alert_delivery_id=uuid4(),
            critical_value_id=critical_value_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            channel=channel,
            recipient_user_id=recipient_user_id,
            recipient_name=recipient_name,
            recipient_contact=recipient_contact,
            status=status,
            delivered_at=datetime.now(UTC),
            detail=detail,
        )


@dataclass(frozen=True, slots=True)
class LabNotification:
    notification_id: UUID
    hospital_id: UUID
    branch_id: UUID
    recipient_user_id: UUID
    kind: str
    entity_type: str
    entity_id: UUID
    title: str
    body: str
    acknowledged_by: UUID | None = None
    acknowledged_at: datetime | None = None
    created_at: datetime | None = None

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        recipient_user_id: UUID,
        kind: str,
        entity_type: str,
        entity_id: UUID,
        title: str,
        body: str,
    ) -> LabNotification:
        return cls(
            notification_id=uuid4(),
            hospital_id=hospital_id,
            branch_id=branch_id,
            recipient_user_id=recipient_user_id,
            kind=kind,
            entity_type=entity_type,
            entity_id=entity_id,
            title=title,
            body=body,
        )

    def acknowledge(self, *, actor_id: UUID, version: int | None = None) -> LabNotification:
        if self.acknowledged_at is not None:
            raise ConflictError("notification already acknowledged")
        return LabNotification(
            notification_id=self.notification_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            recipient_user_id=self.recipient_user_id,
            kind=self.kind,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            title=self.title,
            body=self.body,
            acknowledged_by=actor_id,
            acknowledged_at=datetime.now(UTC),
            created_at=self.created_at,
        )
