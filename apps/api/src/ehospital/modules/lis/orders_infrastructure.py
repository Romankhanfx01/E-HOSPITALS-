"""PostgreSQL repository for laboratory orders (Phase 3.2)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session
from typing import cast

from ehospital.shared.errors import ConflictError

from .orders_domain import LabOrder, LabOrderItem
from .orders_ports import LabOrderRepository


class PgLabOrderRepository(LabOrderRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_item(row: Row[Any]) -> LabOrderItem:
        m = row._mapping
        return LabOrderItem(
            lab_order_item_id=UUID(str(m["lab_order_item_id"])),
            lab_order_id=UUID(str(m["lab_order_id"])),
            lab_test_id=UUID(str(m["lab_test_id"])),
            status=str(m["status"]),
        )

    @staticmethod
    def _to_order(row: Row[Any], items: list[LabOrderItem]) -> LabOrder:
        m = row._mapping
        return LabOrder(
            lab_order_id=UUID(str(m["lab_order_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            visit_id=UUID(str(m["visit_id"])),
            ordered_by=UUID(str(m["ordered_by"])) if m["ordered_by"] else None,
            priority=str(m["priority"]),
            status=str(m["status"]),
            ordered_at=m["ordered_at"],
            version=int(m["version"]),
            items=items,
        )

    def add(self, order: LabOrder, *, actor_id: UUID) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.lab_orders "
                "(lab_order_id, hospital_id, branch_id, visit_id, ordered_by, priority, status, "
                "ordered_at, version) "
                "VALUES (:id, :h, :b, :v, :o, :p, :s, :oa, :ver)"
            ),
            {
                "id": str(order.lab_order_id),
                "h": str(order.hospital_id),
                "b": str(order.branch_id),
                "v": str(order.visit_id),
                "o": str(order.ordered_by) if order.ordered_by else None,
                "p": order.priority,
                "s": order.status,
                "oa": order.ordered_at,
                "ver": order.version,
            },
        )
        for it in order.items:
            self._session.execute(
                text(
                    "INSERT INTO ehospital.lab_order_items "
                    "(lab_order_item_id, lab_order_id, lab_test_id, status) "
                    "VALUES (:id, :oid, :tid, :s)"
                ),
                {
                    "id": str(it.lab_order_item_id),
                    "oid": str(it.lab_order_id),
                    "tid": str(it.lab_test_id),
                    "s": it.status,
                },
            )

    def get(self, order_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabOrder | None:
        row = self._session.execute(
            text(
                "SELECT lab_order_id, hospital_id, branch_id, visit_id, "
                "ordered_by, priority, status, ordered_at, version "
                "FROM ehospital.lab_orders "
                "WHERE lab_order_id = :id AND hospital_id = :h AND branch_id = :b"
            ),
            {"id": str(order_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        if row is None:
            return None
        item_rows = self._session.execute(
            text(
                "SELECT lab_order_item_id, lab_order_id, lab_test_id, status "
                "FROM ehospital.lab_order_items WHERE lab_order_id = :oid"
            ),
            {"oid": str(order_id)},
        ).fetchall()
        items = [self._to_item(r) for r in item_rows]
        return self._to_order(row, items)

    def list_for_visit(
        self, visit_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[LabOrder]:
        rows = self._session.execute(
            text(
                "SELECT lab_order_id, hospital_id, branch_id, visit_id, "
                "ordered_by, priority, status, ordered_at, version "
                "FROM ehospital.lab_orders "
                "WHERE visit_id = :v AND hospital_id = :h AND branch_id = :b "
                "ORDER BY ordered_at DESC"
            ),
            {"v": str(visit_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        result: list[LabOrder] = []
        for row in rows:
            oid = UUID(str(row._mapping["lab_order_id"]))
            item_rows = self._session.execute(
                text(
                    "SELECT lab_order_item_id, lab_order_id, lab_test_id, status "
                    "FROM ehospital.lab_order_items WHERE lab_order_id = :oid"
                ),
                {"oid": str(oid)},
            ).fetchall()
            items = [self._to_item(r) for r in item_rows]
            result.append(self._to_order(row, items))
        return result

    def update(self, order: LabOrder, *, actor_id: UUID, expected_version: int) -> None:
        res = self._session.execute(
            text(
                "UPDATE ehospital.lab_orders SET status = :s, version = version + 1, "
                "updated_at = now() "
                "WHERE lab_order_id = :id AND version = :ver"
            ),
            {"s": order.status, "id": str(order.lab_order_id), "ver": expected_version},
        )
        if cast(Any, res).rowcount == 0:
            raise ConflictError("version mismatch")
        for it in order.items:
            self._session.execute(
                text(
                    "UPDATE ehospital.lab_order_items SET status = :s, updated_at = now() "
                    "WHERE lab_order_item_id = :id"
                ),
                {"s": it.status, "id": str(it.lab_order_item_id)},
            )
