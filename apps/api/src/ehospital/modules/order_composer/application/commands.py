from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TypedDict
from uuid import UUID

from ..domain.order import OrderKind, OrderLine


class OrderDomainKwargs(TypedDict):
    hospital_id: UUID
    branch_id: UUID
    patient_id: UUID
    encounter_id: UUID | None
    kind: OrderKind
    lines: tuple[OrderLine, ...]
    indication: str | None
    priority: str
    created_by: UUID | None
    payment_required: bool
    credit_authorized: bool
    override_reason: str | None


@dataclass(frozen=True, slots=True)
class CreateOrderCommand:
    hospital_id: UUID
    branch_id: UUID
    patient_id: UUID
    encounter_id: UUID | None
    kind: OrderKind
    lines: tuple[OrderLine, ...]
    indication: str | None
    priority: str
    created_by: UUID | None
    payment_required: bool = True
    credit_authorized: bool = False
    override_reason: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_domain_kwargs(self) -> OrderDomainKwargs:
        return {
            "hospital_id": self.hospital_id,
            "branch_id": self.branch_id,
            "patient_id": self.patient_id,
            "encounter_id": self.encounter_id,
            "kind": self.kind,
            "lines": self.lines,
            "indication": self.indication,
            "priority": self.priority,
            "created_by": self.created_by,
            "payment_required": self.payment_required,
            "credit_authorized": self.credit_authorized,
            "override_reason": self.override_reason,
        }
