"""Application service for laboratory orders (Phase 3.2)."""

from __future__ import annotations

from uuid import UUID

from .orders_domain import LabOrder
from .orders_ports import LabOrderRepository


class CreateLabOrder:
    def __init__(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        visit_id: UUID,
        ordered_by: UUID | None,
        priority: str = "ROUTINE",
        test_ids: list[UUID],
    ) -> None:
        self.hospital_id = hospital_id
        self.branch_id = branch_id
        self.visit_id = visit_id
        self.ordered_by = ordered_by
        self.priority = priority
        self.test_ids = test_ids


class LabOrderService:
    def __init__(self, repo: LabOrderRepository) -> None:
        self._repo = repo

    def create(self, cmd: CreateLabOrder, *, actor_id: UUID) -> LabOrder:
        order = LabOrder.create(
            hospital_id=cmd.hospital_id,
            branch_id=cmd.branch_id,
            visit_id=cmd.visit_id,
            ordered_by=cmd.ordered_by,
            priority=cmd.priority,
            test_ids=cmd.test_ids,
        )
        self._repo.add(order, actor_id=actor_id)
        return order

    def get(self, order_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabOrder:
        order = self._repo.get(order_id, hospital_id=hospital_id, branch_id=branch_id)
        if order is None:
            from ehospital.shared.errors import NotFoundError

            raise NotFoundError("lab order not found")
        return order

    def list_for_visit(
        self, visit_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[LabOrder]:
        return self._repo.list_for_visit(visit_id, hospital_id=hospital_id, branch_id=branch_id)

    def cancel(
        self, order_id: UUID, *, hospital_id: UUID, branch_id: UUID, version: int, actor_id: UUID
    ) -> LabOrder:
        order = self.get(order_id, hospital_id=hospital_id, branch_id=branch_id)
        new_order = order.cancel(version=version)
        self._repo.update(new_order, actor_id=actor_id, expected_version=version)
        return new_order
