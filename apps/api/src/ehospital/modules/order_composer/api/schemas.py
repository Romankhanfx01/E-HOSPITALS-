from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field

from ..domain.order import OrderKind


class OrderLineRequest(BaseModel):
    service_id: UUID
    quantity: int = Field(default=1, ge=1)
    metadata: dict[str, str] = Field(default_factory=dict)


class OrderCreateRequest(BaseModel):
    patient_id: UUID
    encounter_id: UUID | None = None
    kind: OrderKind
    lines: list[OrderLineRequest] = Field(min_length=1, max_length=100)
    indication: str | None = Field(default=None, max_length=1000)
    priority: str = Field(default="ROUTINE", max_length=20)
    # Payment is always required by server policy. Credit is separately authorized.
    credit_authorized: bool = False
    override_reason: str | None = Field(default=None, max_length=1000)


class OrderResponse(BaseModel):
    id: UUID
    kind: OrderKind
    status: str
    payment_status: str
    total_minor: int

    class Config:
        from_attributes = True
