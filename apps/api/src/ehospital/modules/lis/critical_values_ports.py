"""Repository ports for laboratory critical values (Phase 3.5)."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .critical_values_domain import LabCriticalValue


class LabCriticalValueRepository(Protocol):
    def add(self, value: LabCriticalValue) -> None: ...
    def get(
        self,
        critical_value_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
    ) -> LabCriticalValue | None: ...
    def list_unacknowledged(
        self, *, hospital_id: UUID, branch_id: UUID
    ) -> list[LabCriticalValue]: ...
    def update(self, value: LabCriticalValue, *, expected_version: int) -> LabCriticalValue: ...
    def exists_for_result(self, lab_result_id: UUID, parameter_id: UUID) -> bool: ...
