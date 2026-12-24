from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from .order import Order


class LISPort(Protocol):
    def accept_order(self, order: Order) -> str: ...


class RISPort(Protocol):
    def accept_order(self, order: Order) -> str: ...


class PaymentGate(Protocol):
    """Pending contract only. Implementations must not charge or mutate payment state."""

    def authorize(self, *, order_id: UUID, amount_minor: int, currency: str) -> str: ...


@runtime_checkable
class ScopedRecords(Protocol):
    def patient_owned(self, patient_id: UUID, hospital_id: UUID, branch_id: UUID) -> bool: ...

    def encounter_owned(
        self, encounter_id: UUID, patient_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> bool: ...


class OrderRepository(Protocol):
    def add(self, order: Order) -> None: ...

    def get(
        self, order_id: UUID, hospital_id: UUID, branch_id: UUID | None = None
    ) -> Order | None: ...


class FeatureFlags(Protocol):
    def enabled(self, name: str, *, hospital_id: UUID, branch_id: UUID | None = None) -> bool: ...
