"""Billing domain rules (pure functions)."""

from __future__ import annotations

from enum import StrEnum

from ehospital.shared.errors import AppError


class ChargeStatus(StrEnum):
    UNBILLED = "UNBILLED"
    BILLED = "BILLED"
    VOID = "VOID"


VALID_STATUSES = {s.value for s in ChargeStatus}


def validate_status(status: str) -> str:
    if status not in VALID_STATUSES:
        raise AppError("BILL_INVALID_STATUS", "invalid charge status", 422)
    return status