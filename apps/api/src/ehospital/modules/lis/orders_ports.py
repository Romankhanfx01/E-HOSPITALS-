"""Repository ports for laboratory orders (Phase 3.2)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from uuid import UUID

from .orders_domain import LabOrder


class LabOrderRepository(ABC):
    @abstractmethod
    def add(self, order: LabOrder, *, actor_id: UUID) -> None: ...

    @abstractmethod
    def get(self, order_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabOrder | None: ...

    @abstractmethod
    def list_for_visit(
        self, visit_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[LabOrder]: ...

    @abstractmethod
    def update(self, order: LabOrder, *, actor_id: UUID, expected_version: int) -> None: ...
