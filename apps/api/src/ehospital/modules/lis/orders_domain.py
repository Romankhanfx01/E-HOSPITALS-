"""Laboratory orders domain (Phase 3.2, LAB-001)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.shared.errors import ConflictError

_ORDER_PRIORITY = {"ROUTINE", "URGENT", "STAT", "EMERGENCY"}
_ORDER_STATUS = {"ORDERED", "COLLECTED", "IN_PROGRESS", "COMPLETED", "CANCELLED"}
_ITEM_STATUS = {"ORDERED", "COLLECTED", "IN_PROGRESS", "COMPLETED", "CANCELLED"}


class OrderPriority(StrEnum):
    ROUTINE = "ROUTINE"
    URGENT = "URGENT"
    STAT = "STAT"
    EMERGENCY = "EMERGENCY"


class OrderStatus(StrEnum):
    ORDERED = "ORDERED"
    COLLECTED = "COLLECTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class ItemStatus(StrEnum):
    ORDERED = "ORDERED"
    COLLECTED = "COLLECTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class LabOrderItem:
    lab_order_item_id: UUID
    lab_order_id: UUID
    lab_test_id: UUID
    status: str = "ORDERED"

    @classmethod
    def create(cls, *, lab_order_id: UUID, lab_test_id: UUID) -> LabOrderItem:
        return cls(lab_order_item_id=uuid4(), lab_order_id=lab_order_id, lab_test_id=lab_test_id)


@dataclass(frozen=True, slots=True)
class LabOrder:
    lab_order_id: UUID
    hospital_id: UUID
    branch_id: UUID
    visit_id: UUID
    ordered_by: UUID | None
    priority: str
    status: str
    ordered_at: datetime
    version: int = 1
    items: list[LabOrderItem] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        visit_id: UUID,
        ordered_by: UUID | None,
        priority: str = "ROUTINE",
        test_ids: list[UUID],
    ) -> LabOrder:
        p = priority.strip().upper()
        if p not in _ORDER_PRIORITY:
            raise ValueError("invalid priority")
        if not test_ids:
            raise ValueError("at least one test required")
        oid = uuid4()
        items = [LabOrderItem.create(lab_order_id=oid, lab_test_id=t) for t in test_ids]
        return cls(
            lab_order_id=oid,
            hospital_id=hospital_id,
            branch_id=branch_id,
            visit_id=visit_id,
            ordered_by=ordered_by,
            priority=p,
            status="ORDERED",
            ordered_at=datetime.now(),
            version=1,
            items=items,
        )

    def cancel(self, *, version: int) -> LabOrder:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status in ("COMPLETED", "CANCELLED"):
            raise ValueError("cannot cancel completed/cancelled order")
        return LabOrder(
            lab_order_id=self.lab_order_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            visit_id=self.visit_id,
            ordered_by=self.ordered_by,
            priority=self.priority,
            status="CANCELLED",
            ordered_at=self.ordered_at,
            version=self.version + 1,
            items=[
                LabOrderItem(
                    lab_order_item_id=i.lab_order_item_id,
                    lab_order_id=i.lab_order_id,
                    lab_test_id=i.lab_test_id,
                    status="CANCELLED",
                )
                for i in self.items
            ],
        )
