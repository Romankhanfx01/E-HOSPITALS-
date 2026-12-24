"""PostgreSQL persistence and scoped ownership checks for order composition."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ..domain.order import Order, OrderKind, OrderLine, OrderStatus, PaymentStatus
from ..domain.ports import OrderRepository, ScopedRecords


class PgOrderRepository(OrderRepository, ScopedRecords):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Order:
        m = row._mapping
        return Order(
            id=UUID(str(m["order_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            patient_id=UUID(str(m["patient_id"])),
            encounter_id=UUID(str(m["encounter_id"])) if m["encounter_id"] else None,
            kind=OrderKind(m["kind"]),
            lines=tuple(
                OrderLine(
                    UUID(str(line["service_id"])),
                    line["code"],
                    line["name"],
                    line["quantity"],
                    line["unit_price_minor"],
                    line.get("metadata", {}),
                )
                for line in (m["lines"] or [])
            ),
            indication=m["indication"],
            priority=m["priority"],
            status=OrderStatus(m["status"]),
            payment_status=PaymentStatus(m["payment_status"]),
            override_reason=m["override_reason"],
            created_by=(UUID(str(m["created_by"])) if m["created_by"] else None),
            created_at=m["created_at"],
        )

    def patient_owned(self, patient_id: UUID, hospital_id: UUID, branch_id: UUID) -> bool:
        statement = text(
            "SELECT 1 FROM ehospital.patients "
            "WHERE patient_id=:p AND hospital_id=:h AND branch_id=:b "
            "AND deceased_at IS NULL AND status NOT IN ('MERGED', 'DEACTIVATED', 'DECEASED')"
        )
        return bool(
            self._session.execute(
                statement,
                {"p": patient_id, "h": hospital_id, "b": branch_id},
            ).first()
        )

    def encounter_owned(
        self, encounter_id: UUID, patient_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> bool:
        return bool(
            self._session.execute(
                text(
                    "SELECT 1 FROM ehospital.patient_visits "
                    "WHERE visit_id=:e AND patient_id=:p "
                    "AND hospital_id=:h AND branch_id=:b"
                ),
                {"e": encounter_id, "p": patient_id, "h": hospital_id, "b": branch_id},
            ).first()
        )

    def add(self, order: Order) -> None:
        self._session.execute(
            text("""
            INSERT INTO ehospital.orders
              (order_id, hospital_id, branch_id, patient_id, encounter_id,
               kind, lines, indication, priority, status, payment_status,
               override_reason, created_by, created_at)
            VALUES (:id, :h, :b, :p, :e, :k, CAST(:lines AS jsonb), :i,
                    :priority, :status, :payment, :reason, :by, :at)
        """),
            {
                "id": order.id,
                "h": order.hospital_id,
                "b": order.branch_id,
                "p": order.patient_id,
                "e": order.encounter_id,
                "k": order.kind.value,
                "lines": __import__("json").dumps(
                    [asdict(line) for line in order.lines], default=str
                ),
                "i": order.indication,
                "priority": order.priority,
                "status": order.status.value,
                "payment": order.payment_status.value,
                "reason": order.override_reason,
                "by": order.created_by,
                "at": order.created_at,
            },
        )

    def get(self, order_id: UUID, hospital_id: UUID, branch_id: UUID | None = None) -> Order | None:
        row = self._session.execute(
            text(
                "SELECT * FROM ehospital.orders "
                "WHERE order_id=:id AND hospital_id=:h "
                "AND (:b IS NULL OR branch_id=:b)"
            ),
            {"id": order_id, "h": hospital_id, "b": branch_id},
        ).first()
        return self._to_domain(row) if row else None
