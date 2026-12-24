from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from uuid import UUID

from .domain import Medicine


class MedicineRepository(ABC):
    @abstractmethod
    def add(self, medicine: Medicine) -> None: ...
    @abstractmethod
    def get(self, medicine_id: UUID) -> Medicine | None: ...
    @abstractmethod
    def get_by_code(self, hospital_id: UUID, code: str) -> Medicine | None: ...
    @abstractmethod
    def list_by_scope(
        self,
        hospital_id: UUID,
        *,
        branch_id: UUID | None = None,
        query: str | None = None,
        status: str | None = None,
    ) -> Sequence[Medicine]: ...
    @abstractmethod
    def save(self, medicine: Medicine, *, expected_version: int) -> None: ...
