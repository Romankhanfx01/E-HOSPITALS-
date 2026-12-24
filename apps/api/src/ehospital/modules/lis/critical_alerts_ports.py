"""Ports for laboratory alert deliveries and notifications."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .critical_alerts_domain import AlertDelivery, LabNotification


class AlertDeliveryRepository(Protocol):
    def add(self, delivery: AlertDelivery) -> None: ...
    def list_for_critical(
        self, critical_value_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[AlertDelivery]: ...


class LabNotificationRepository(Protocol):
    def add(self, notification: LabNotification) -> None: ...
    def get(
        self, notification_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> LabNotification | None: ...
    def list_for_recipient(
        self, *, hospital_id: UUID, branch_id: UUID, recipient_user_id: UUID
    ) -> list[LabNotification]: ...
    def acknowledge(self, notification: LabNotification) -> None: ...


class RecipientLookup(Protocol):
    def ordering_doctor_recipient(
        self, lab_order_item_id: UUID
    ) -> tuple[UUID, str, str | None] | None: ...
    def user_display(self, user_id: UUID) -> tuple[str, str | None]: ...
