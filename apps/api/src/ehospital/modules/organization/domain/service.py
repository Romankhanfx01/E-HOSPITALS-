"""Service catalogue and effective-dated prices (ADM-002)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.modules.organization.domain.branch import normalize_code
from ehospital.shared.money import CENT

SERVICE_CATEGORIES = frozenset(
    {"CONSULTATION", "LAB", "RADIOLOGY", "PROCEDURE", "PHARMACY", "OTHER"}
)
_PAYER = re.compile(r"^[A-Z0-9][A-Z0-9_-]{0,59}$")


class ServiceStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


def validate_price(amount: Decimal) -> Decimal:
    if not isinstance(amount, Decimal):
        raise TypeError("Price must be a Decimal, never a float")
    if not amount.is_finite() or amount < 0:
        raise ValueError("Price must be zero or positive")
    exponent = amount.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -2:
        raise ValueError("Price supports at most two decimal places")
    return amount.quantize(CENT)


@dataclass(slots=True)
class Service:
    id: UUID
    hospital_id: UUID
    code: str
    name: str
    category: str
    department_id: UUID | None = None
    description: str | None = None
    tax_applicable: bool = False
    status: ServiceStatus = ServiceStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        code: str,
        name: str,
        category: str,
        department_id: UUID | None = None,
        description: str | None = None,
        tax_applicable: bool = False,
    ) -> Service:
        clean_name = name.strip()
        if not clean_name or len(clean_name) > 180:
            raise ValueError("Service name is required and at most 180 characters")
        cat = category.strip().upper()
        if cat not in SERVICE_CATEGORIES:
            raise ValueError(f"Unknown service category: {category}")
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            code=normalize_code(code, "service code"),
            name=clean_name,
            category=cat,
            department_id=department_id,
            description=description.strip() if description and description.strip() else None,
            tax_applicable=bool(tax_applicable),
        )

    def update(
        self,
        *,
        name: str,
        category: str,
        department_id: UUID | None,
        description: str | None,
        tax_applicable: bool,
    ) -> None:
        clean_name = name.strip()
        if not clean_name or len(clean_name) > 180:
            raise ValueError("Service name is required and at most 180 characters")
        cat = category.strip().upper()
        if cat not in SERVICE_CATEGORIES:
            raise ValueError(f"Unknown service category: {category}")
        self.name = clean_name
        self.category = cat
        self.department_id = department_id
        self.description = description.strip() if description and description.strip() else None
        self.tax_applicable = bool(tax_applicable)
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        self.status = ServiceStatus.INACTIVE
        self.updated_at = datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class ServicePrice:
    """A tariff row. Intervals are half-open: effective_from <= day < effective_to."""

    id: UUID
    service_id: UUID
    branch_id: UUID
    payer_code: str
    amount: Decimal
    effective_from: date
    effective_to: date | None = None
    change_reason: str | None = None
    created_by: UUID | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount", validate_price(self.amount))
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise ValueError("effective_to must be after effective_from")
        payer = self.payer_code.strip().upper()
        if not _PAYER.fullmatch(payer):
            raise ValueError("payer_code must be an uppercase code (A-Z, 0-9, _, -)")
        object.__setattr__(self, "payer_code", payer)

    @classmethod
    def create(
        cls,
        *,
        service_id: UUID,
        branch_id: UUID,
        payer_code: str,
        amount: Decimal,
        effective_from: date,
        reason: str,
        created_by: UUID | None,
    ) -> ServicePrice:
        clean_reason = reason.strip()
        if not clean_reason:
            raise ValueError("A price change requires a reason")
        return cls(
            id=uuid4(),
            service_id=service_id,
            branch_id=branch_id,
            payer_code=payer_code,
            amount=amount,
            effective_from=effective_from,
            change_reason=clean_reason,
            created_by=created_by,
        )

    def is_effective_on(self, on_date: date) -> bool:
        if on_date < self.effective_from:
            return False
        return self.effective_to is None or on_date < self.effective_to

    def closed_at(self, new_effective_from: date) -> ServicePrice:
        """The same tariffs row closed when a newer price takes effect."""
        if new_effective_from <= self.effective_from:
            raise ValueError("New price effective date must be after the current effective date")
        return replace(self, effective_to=new_effective_from)
