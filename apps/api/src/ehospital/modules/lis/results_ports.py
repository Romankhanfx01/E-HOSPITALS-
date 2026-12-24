"""Repository ports for laboratory results (Phase 3.4)."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .results_domain import LabResult, LabResultItem, ResultContext


class ResultContextProvider(Protocol):
    """Resolve effective ranges, critical limits, delta checks and ordering doctor."""

    def resolve(
        self, *, lab_order_item_id: UUID, items: list[LabResultItem]
    ) -> dict[UUID, ResultContext]: ...

    def ordering_doctor_id(self, lab_order_item_id: UUID) -> UUID | None: ...


class LabResultRepository(Protocol):
    def add(self, result: LabResult) -> None: ...
    def get(self, result_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabResult | None: ...
    def list_for_order_item(self, order_item_id: UUID) -> list[LabResult]: ...
    def update(self, result: LabResult, *, expected_version: int) -> LabResult: ...
    def amend(
        self, original: LabResult, amended: LabResult, *, expected_version: int
    ) -> LabResult: ...
    def list_published(
        self, *, hospital_id: UUID, branch_id: UUID, lab_order_item_id: UUID | None = None
    ) -> list[LabResult]: ...


class ResultLifecycleHooks(Protocol):
    """Side effects that must commit atomically with verification and amendment."""

    def on_verify(self, result: LabResult, *, actor_id: UUID) -> None: ...
    def on_amend(self, original: LabResult, amended: LabResult, *, actor_id: UUID) -> None: ...
