from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4


class OrderKind(StrEnum):
    LAB = "LAB"
    RADIOLOGY = "RADIOLOGY"


class OrderStatus(StrEnum):
    DRAFT = "DRAFT"
    CREATED = "CREATED"
    CANCELLED = "CANCELLED"


class PaymentStatus(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING = "PENDING"
    PAID = "PAID"
    CREDIT_AUTHORIZED = "CREDIT_AUTHORIZED"


@dataclass(frozen=True, slots=True)
class OrderLine:
    service_id: UUID
    code: str
    name: str
    quantity: int = 1
    unit_price_minor: int = 0
    metadata: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.code.strip() or not self.name.strip():
            raise ValueError("order line code and name are required")
        if self.quantity < 1 or self.unit_price_minor < 0:
            raise ValueError("quantity must be positive and price cannot be negative")


@dataclass(slots=True)
class Order:
    id: UUID
    hospital_id: UUID
    branch_id: UUID
    patient_id: UUID
    encounter_id: UUID | None
    kind: OrderKind
    lines: tuple[OrderLine, ...]
    indication: str | None
    priority: str
    status: OrderStatus = OrderStatus.CREATED
    payment_status: PaymentStatus = PaymentStatus.PENDING
    override_reason: str | None = None
    created_by: UUID | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def total_minor(self) -> int:
        return sum(line.quantity * line.unit_price_minor for line in self.lines)

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID,
        encounter_id: UUID | None,
        kind: OrderKind,
        lines: tuple[OrderLine, ...],
        indication: str | None,
        priority: str,
        created_by: UUID | None = None,
        payment_required: bool = True,
        credit_authorized: bool = False,
        override_reason: str | None = None,
    ) -> Order:
        if not lines:
            raise ValueError("at least one order line is required")
        reason = override_reason.strip() if override_reason else None
        if credit_authorized and not reason:
            raise ValueError("credit authorization requires an override reason")
        payment = (
            PaymentStatus.CREDIT_AUTHORIZED
            if credit_authorized
            else PaymentStatus.PENDING
            if payment_required
            else PaymentStatus.NOT_REQUIRED
        )
        return cls(
            uuid4(),
            hospital_id,
            branch_id,
            patient_id,
            encounter_id,
            kind,
            lines,
            indication.strip() if indication and indication.strip() else None,
            priority.strip().upper() or "ROUTINE",
            payment_status=payment,
            override_reason=reason,
            created_by=created_by,
        )

    def cancel(self, reason: str) -> None:
        if not reason.strip():
            raise ValueError("cancellation reason is required")
        if self.status is OrderStatus.CANCELLED:
            raise ValueError("order is already cancelled")
        self.status = OrderStatus.CANCELLED
