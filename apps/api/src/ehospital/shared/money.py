"""Money value object. PKR to two decimals, never float."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str = "PKR"

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            raise TypeError("Money.amount must be a Decimal")
        object.__setattr__(self, "amount", self.amount.quantize(CENT, rounding=ROUND_HALF_UP))

    @classmethod
    def from_value(cls, value: Decimal | int | str, currency: str = "PKR") -> Money:
        if isinstance(value, bool) or isinstance(value, float):
            raise TypeError("Money must never be constructed from float")
        return cls(Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP), currency)

    def _assert_same_currency(self, other: Money) -> None:
        if self.currency != other.currency:
            raise ValueError("Cannot combine amounts in different currencies")

    def __add__(self, other: Money) -> Money:
        self._assert_same_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: Money) -> Money:
        self._assert_same_currency(other)
        return Money(self.amount - other.amount, self.currency)

    def format(self) -> str:
        return f"{self.currency} {self.amount:,.2f}"
