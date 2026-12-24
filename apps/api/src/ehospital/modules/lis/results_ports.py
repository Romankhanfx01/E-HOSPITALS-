"""Repository ports for laboratory results (Phase 3.4)."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .results_domain import LabResult


class LabResultRepository(Protocol):
    def add(self, result: LabResult) -> None: ...
    def get(self, result_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabResult | None: ...
    def list_for_order_item(self, order_item_id: UUID) -> list[LabResult]: ...
    def update(self, result: LabResult, *, expected_version: int) -> LabResult: ...
