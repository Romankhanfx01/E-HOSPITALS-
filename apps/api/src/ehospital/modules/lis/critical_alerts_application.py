"""Application service for laboratory critical alert delivery and notifications."""

from __future__ import annotations

from uuid import UUID

from ehospital.shared.errors import NotFoundError

from .critical_alerts_domain import (
    AlertDelivery,
    DeliveryChannel,
    DeliveryStatus,
    LabNotification,
    NotificationKind,
)
from .critical_alerts_ports import (
    AlertDeliveryRepository,
    LabNotificationRepository,
    RecipientLookup,
)
from .critical_values_domain import LabCriticalValue
from .critical_values_ports import LabCriticalValueRepository
from .results_domain import LabResult

_NO_GATEWAY_DETAIL = (
    "No live SMS/telephony gateway is configured; delivery logged as pending "
    "for manual dispatch or gateway integration."
)


class CriticalAlertService:
    def __init__(
        self,
        *,
        deliveries: AlertDeliveryRepository,
        notifications: LabNotificationRepository,
        recipients: RecipientLookup,
        critical_repo: LabCriticalValueRepository,
    ) -> None:
        self._deliveries = deliveries
        self._notifications = notifications
        self._recipients = recipients
        self._critical_repo = critical_repo

    def dispatch_critical(
        self, value: LabCriticalValue, *, actor_id: UUID
    ) -> tuple[LabNotification, list[AlertDelivery]]:
        """Record immediate in-app alert plus honestly logged SMS/call-log channels."""
        recipient = self._recipients.ordering_doctor_recipient(value.lab_order_item_id)
        if recipient is None:
            name, contact = self._recipients.user_display(actor_id)
            recipient_user, recipient_name, recipient_contact = actor_id, name, contact
            pending_detail = (
                "Ordering doctor user could not be resolved from the order; " + _NO_GATEWAY_DETAIL
            )
        else:
            recipient_user, recipient_name, recipient_contact = recipient
            pending_detail = _NO_GATEWAY_DETAIL

        value_display = (
            f"{value.value_numeric:g} {value.unit or ''}".strip()
            if value.value_numeric is not None
            else str(value.value_text or "critical value")
        )
        notification = LabNotification.create(
            hospital_id=value.hospital_id,
            branch_id=value.branch_id,
            recipient_user_id=recipient_user,
            kind=NotificationKind.CRITICAL_VALUE,
            entity_type="lab_critical_value",
            entity_id=value.critical_value_id,
            title="Critical laboratory value requires acknowledgement",
            body=f"Critical result {value_display}. Parameter {value.parameter_id}.",
        )
        self._notifications.add(notification)
        sent = [
            AlertDelivery.create(
                critical_value_id=value.critical_value_id,
                hospital_id=value.hospital_id,
                branch_id=value.branch_id,
                channel=DeliveryChannel.IN_APP,
                recipient_user_id=recipient_user,
                recipient_name=recipient_name,
                recipient_contact=recipient_contact,
                status=DeliveryStatus.DELIVERED,
                detail="In-app notification created and timestamped.",
            )
        ]
        for channel in (DeliveryChannel.SMS, DeliveryChannel.CALL_LOG):
            sent.append(
                AlertDelivery.create(
                    critical_value_id=value.critical_value_id,
                    hospital_id=value.hospital_id,
                    branch_id=value.branch_id,
                    channel=channel,
                    recipient_user_id=recipient_user,
                    recipient_name=recipient_name,
                    recipient_contact=recipient_contact,
                    status=DeliveryStatus.PENDING,
                    detail=pending_detail,
                )
            )
        for delivery in sent:
            self._deliveries.add(delivery)
        return notification, sent

    def notify_amendment(self, result: LabResult, *, actor_id: UUID) -> LabNotification | None:
        """Re-notify the ordering doctor when a published report is amended."""
        recipient = self._recipients.ordering_doctor_recipient(result.lab_order_item_id)
        if recipient is None:
            recipient_user = actor_id
        else:
            recipient_user = recipient[0]
        notification = LabNotification.create(
            hospital_id=result.hospital_id,
            branch_id=result.branch_id,
            recipient_user_id=recipient_user,
            kind=NotificationKind.AMENDED_REPORT,
            entity_type="lab_result",
            entity_id=result.lab_result_id,
            title="Amended laboratory report issued",
            body=(
                f"Report amended (version {result.version_no}). "
                f"Reason: {result.amendment_reason or ''}"
            ),
        )
        self._notifications.add(notification)
        return notification

    def list_deliveries(
        self, critical_value_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[AlertDelivery]:
        return self._deliveries.list_for_critical(
            critical_value_id, hospital_id=hospital_id, branch_id=branch_id
        )

    def list_notifications(
        self, *, hospital_id: UUID, branch_id: UUID, recipient_user_id: UUID
    ) -> list[LabNotification]:
        return self._notifications.list_for_recipient(
            hospital_id=hospital_id, branch_id=branch_id, recipient_user_id=recipient_user_id
        )

    def get_notification(
        self, notification_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> LabNotification:
        n = self._notifications.get(notification_id, hospital_id=hospital_id, branch_id=branch_id)
        if n is None:
            raise NotFoundError("notification not found")
        return n

    def acknowledge_notification(
        self,
        notification_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
    ) -> LabNotification:
        n = self.get_notification(notification_id, hospital_id=hospital_id, branch_id=branch_id)
        if n.recipient_user_id != actor_id:
            raise NotFoundError("notification not found")
        updated = n.acknowledge(actor_id=actor_id)
        # Self-contained update through repository get/add pattern is avoided by
        # updating the single acknowledgement column in the repository below.
        self._notifications.acknowledge(updated)
        return updated

    def escalations(self, *, hospital_id: UUID, branch_id: UUID) -> list[LabCriticalValue]:
        return self._critical_repo.list_unacknowledged(hospital_id=hospital_id, branch_id=branch_id)
