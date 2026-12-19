from decimal import Decimal

import pytest

from ehospital.shared.money import Money


def test_money_rounds_half_up_at_two_decimals() -> None:
    assert Money.from_value("10.005").amount == Decimal("10.01")


def test_money_accepts_integer_and_decimal() -> None:
    assert Money.from_value(10).amount == Decimal("10.00")
    assert Money.from_value(Decimal("2.5")).amount == Decimal("2.50")


def test_money_rejects_float() -> None:
    with pytest.raises(TypeError):
        Money.from_value(1.5)  # type: ignore[arg-type]


def test_money_arithmetic_requires_same_currency() -> None:
    total = Money.from_value("5.00") + Money.from_value("2.50")
    assert total.amount == Decimal("7.50")
    with pytest.raises(ValueError):
        total + Money.from_value("1.00", currency="USD")


def test_money_format_uses_pkr_fixed_precision() -> None:
    assert Money.from_value("1234.5").format() == "PKR 1,234.50"
