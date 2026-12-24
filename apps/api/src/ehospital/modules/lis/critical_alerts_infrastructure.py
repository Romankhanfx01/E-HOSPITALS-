"""PostgreSQL persistence for laboratory alert deliveries and notifications."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError

from .critical_alerts_domain import AlertDelivery, LabNotification
from .critical_alerts_ports import (
    AlertDeliveryRepository,
    LabNotificationRepository,
    RecipientLookup,
)

_DELIVERY_COLUMNS = (
    "alert_delivery_id, critical_value_id, hospital_id, branch_id, channel, "
    "recipient_user_id, recipient_name, recipient_contact, status, delivered_at, detail"
)
_NOTIFICATION_COLUMNS = (
    "notification_id, hospital_id, branch_id, recipient_user_id, kind, "
    "entity_type, entity_id, title, body, acknowledged_by, acknowledged_at, created_at"
)


def _uuid(value: Any) -> UUID | None:
    return UUID(str(value)) if value is not None else None


class PgAlertDeliveryRepository(AlertDeliveryRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_row(row: Row[Any]) -> AlertDelivery:
        m = row._mapping
        return AlertDelivery(
            alert_delivery_id=UUID(str(m["alert_delivery_id"])),
            critical_value_id=UUID(str(m["critical_value_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            channel=str(m["channel"]),
            recipient_user_id=_uuid(m["recipient_user_id"]),
            recipient_name=m["recipient_name"],
            recipient_contact=m["recipient_contact"],
            status=str(m["status"]),
            delivered_at=m["delivered_at"],
            detail=m["detail"],
        )

    def add(self, delivery: AlertDelivery) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.lab_critical_alert_deliveries ("  # nosec B608 - static column list; bound params
                + _DELIVERY_COLUMNS
                + ", created_at) VALUES (:id, :cv, :h, :b, :ch, :ruid, "
                ":rname, :rcontact, :st, :da, :detail, now())"
            ),
            {
                "id": str(delivery.alert_delivery_id),
                "cv": str(delivery.critical_value_id),
                "h": str(delivery.hospital_id),
                "b": str(delivery.branch_id),
                "ch": delivery.channel,
                "ruid": str(delivery.recipient_user_id) if delivery.recipient_user_id else None,
                "rname": delivery.recipient_name,
                "rcontact": delivery.recipient_contact,
                "st": delivery.status,
                "da": delivery.delivered_at,
                "detail": delivery.detail,
            },
        )

    def list_for_critical(
        self, critical_value_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[AlertDelivery]:
        rows = self._session.execute(
            text(
                "SELECT " + _DELIVERY_COLUMNS + " FROM ehospital.lab_critical_alert_deliveries "  # nosec B608 - static column list; bound params
                "WHERE critical_value_id = :cv AND hospital_id = :h AND branch_id = :b "
                "ORDER BY delivered_at DESC"
            ),
            {"cv": str(critical_value_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [self._to_row(r) for r in rows]


class PgLabNotificationRepository(LabNotificationRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_row(row: Row[Any]) -> LabNotification:
        m = row._mapping
        return LabNotification(
            notification_id=UUID(str(m["notification_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            recipient_user_id=UUID(str(m["recipient_user_id"])),
            kind=str(m["kind"]),
            entity_type=str(m["entity_type"]),
            entity_id=UUID(str(m["entity_id"])),
            title=str(m["title"]),
            body=str(m["body"]),
            acknowledged_by=_uuid(m["acknowledged_by"]),
            acknowledged_at=m["acknowledged_at"],
            created_at=m["created_at"],
        )

    def add(self, notification: LabNotification) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.lab_notifications (" + _NOTIFICATION_COLUMNS + ") "  # nosec B608 - static column list; bound params
                "VALUES (:id, :h, :b, :ruid, :kind, :etype, :eid, :title, :body, :ab, :aa, now())"
            ),
            {
                "id": str(notification.notification_id),
                "h": str(notification.hospital_id),
                "b": str(notification.branch_id),
                "ruid": str(notification.recipient_user_id),
                "kind": notification.kind,
                "etype": notification.entity_type,
                "eid": str(notification.entity_id),
                "title": notification.title,
                "body": notification.body,
                "ab": str(notification.acknowledged_by) if notification.acknowledged_by else None,
                "aa": notification.acknowledged_at,
            },
        )

    def get(
        self, notification_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> LabNotification | None:
        row = self._session.execute(
            text(
                "SELECT " + _NOTIFICATION_COLUMNS + " FROM ehospital.lab_notifications "  # nosec B608 - static column list; bound params
                "WHERE notification_id = :id AND hospital_id = :h AND branch_id = :b"
            ),
            {"id": str(notification_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        return self._to_row(row) if row is not None else None

    def list_for_recipient(
        self, *, hospital_id: UUID, branch_id: UUID, recipient_user_id: UUID
    ) -> list[LabNotification]:
        rows = self._session.execute(
            text(
                "SELECT " + _NOTIFICATION_COLUMNS + " FROM ehospital.lab_notifications "  # nosec B608 - static column list; bound params
                "WHERE hospital_id = :h AND branch_id = :b AND recipient_user_id = :ruid "
                "ORDER BY created_at DESC"
            ),
            {
                "h": str(hospital_id),
                "b": str(branch_id),
                "ruid": str(recipient_user_id),
            },
        ).fetchall()
        return [self._to_row(r) for r in rows]

    def acknowledge(self, notification: LabNotification) -> None:
        result = self._session.execute(
            text(
                "UPDATE ehospital.lab_notifications SET acknowledged_by = :ab, "
                "acknowledged_at = :aa WHERE notification_id = :id "
                "AND acknowledged_at IS NULL"
            ),
            {
                "ab": str(notification.acknowledged_by) if notification.acknowledged_by else None,
                "aa": notification.acknowledged_at,
                "id": str(notification.notification_id),
            },
        )
        if result.rowcount == 0:  # type: ignore[attr-defined]
            raise ConflictError("notification already acknowledged")


class PgRecipientLookup(RecipientLookup):
    """Resolve ordering doctor's user account from a lab order item."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def ordering_doctor_recipient(
        self, lab_order_item_id: UUID
    ) -> tuple[UUID, str, str | None] | None:
        row = self._session.execute(
            text(
                "SELECT u.user_id, s.full_name, u.mobile "
                "FROM ehospital.lab_order_items loi "
                "JOIN ehospital.lab_orders lo ON lo.lab_order_id = loi.lab_order_id "
                "JOIN ehospital.doctors d ON d.doctor_id = lo.ordered_by "
                "JOIN ehospital.staff s ON s.staff_id = d.staff_id "
                "JOIN ehospital.users u ON u.user_id = s.user_id "
                "WHERE loi.lab_order_item_id = :oi"
            ),
            {"oi": str(lab_order_item_id)},
        ).fetchone()
        if row is None:
            return None
        return UUID(str(row[0])), str(row[1]), row[2]

    def user_display(self, user_id: UUID) -> tuple[str, str | None]:
        row = self._session.execute(
            text(
                "SELECT COALESCE(s.full_name, u.username), u.mobile "
                "FROM ehospital.users u "
                "LEFT JOIN ehospital.staff s ON s.user_id = u.user_id "
                "WHERE u.user_id = :uid"
            ),
            {"uid": str(user_id)},
        ).fetchone()
        if row is None:
            return str(user_id), None
        return str(row[0]), row[1]
