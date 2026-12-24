"""Repository ports owned by Reception."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from ehospital.modules.reception.domain.appointment import Appointment


class AppointmentRepository(ABC):
    @abstractmethod
    def add(self, appointment: Appointment) -> None: ...
    @abstractmethod
    def get(self, appointment_id: UUID) -> Appointment | None: ...
    @abstractmethod
    def get_by_number(self, hospital_id: UUID, appointment_no: str) -> Appointment | None: ...
    @abstractmethod
    def list_by_scope(
        self,
        hospital_id: UUID,
        branch_id: UUID,
        *,
        from_at: datetime | None = None,
        to_at: datetime | None = None,
    ) -> Sequence[Appointment]: ...
    @abstractmethod
    def save(self, appointment: Appointment, *, expected_version: int) -> None: ...
