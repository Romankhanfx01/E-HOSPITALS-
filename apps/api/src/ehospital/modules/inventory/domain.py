"""Inventory domain rules (pure functions)."""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum

from ehospital.shared.errors import AppError


class ReceiptStatus(StrEnum):
    DRAFT = "DRAFT"
    RECEIVED = "RECEIVED"
    POSTED = "POSTED"
    VOID = "VOID"


VALID_STATUSES = {s.value for s in ReceiptStatus}


def validate_status(status: str) -> str:
    if status not in VALID_STATUSES:
        raise AppError("INV_INVALID_STATUS", "invalid receipt status", 422)
    return status


def validate_quantity(quantity: Decimal) -> None:
    if quantity is None or quantity <= 0:
        raise AppError("INV_INVALID_QUANTITY", "quantity must be > 0", 422)


def validate_amount(amount_minor: int) -> None:
    if amount_minor is None or amount_minor < 0:
        raise AppError("INV_INVALID_AMOUNT", "amount_minor must be >= 0", 422)
