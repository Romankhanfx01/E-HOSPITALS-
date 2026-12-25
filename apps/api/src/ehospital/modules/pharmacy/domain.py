"""Pure domain rules for Phase 4 pharmacy (PHAR-002/003/004/006/010).

No framework or persistence imports: import-linter `domain-is-pure` contract.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class BatchAvailability:
    batch_id: UUID
    batch_no: str
    expiry_date: date
    on_hand: Decimal
    status: str = "AVAILABLE"


@dataclass(frozen=True, slots=True)
class FefoAllocation:
    batch_id: UUID
    batch_no: str
    expiry_date: date
    quantity: Decimal
    fefo_rank: int


@dataclass(frozen=True, slots=True)
class PartialFillState:
    authorized: Decimal
    dispensed: Decimal
    remaining: Decimal
    status: str


@dataclass(frozen=True, slots=True)
class StockAdjustment:
    """Result of a single ledger-backed stock movement."""

    balance: Decimal
    transaction_id: UUID


def fefo_allocations(
    batches: list[BatchAvailability], quantity: Decimal, *, today: date
) -> list[FefoAllocation]:
    """Allocate `quantity` from earliest-expiry, non-expired, non-quarantined batches.

    A single batch's `on_hand` is the row-locked value read inside the caller's
    transaction; this function never mutates input and never performs I/O.
    """
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    eligible = [
        b for b in batches if b.status == "AVAILABLE" and b.expiry_date >= today and b.on_hand > 0
    ]
    eligible.sort(key=lambda b: (b.expiry_date, str(b.batch_id)))
    remaining = quantity
    allocations: list[FefoAllocation] = []
    for rank, batch in enumerate(eligible, start=1):
        if remaining <= 0:
            break
        take = min(batch.on_hand, remaining)
        allocations.append(
            FefoAllocation(
                batch_id=batch.batch_id,
                batch_no=batch.batch_no,
                expiry_date=batch.expiry_date,
                quantity=take,
                fefo_rank=rank,
            )
        )
        remaining -= take
    if remaining > 0:
        raise ValueError("insufficient non-expired, non-quarantined stock")
    return allocations


def partial_fill_state(authorized: Decimal, dispensed: Decimal) -> PartialFillState:
    """Compute remaining quantity and prescription fill status, forbidding over-dispense."""
    if authorized <= 0 or dispensed < 0:
        raise ValueError("invalid dispensing quantities")
    if dispensed > authorized:
        raise ValueError("dispensed quantity exceeds authorized quantity")
    remaining = authorized - dispensed
    return PartialFillState(
        authorized=authorized,
        dispensed=dispensed,
        remaining=remaining,
        status="DISPENSED" if remaining == 0 else "PARTIAL",
    )


def assert_dispensing_window(
    status: str, valid_from: date, valid_until: date | None, *, today: date
) -> None:
    """Only finalized prescriptions inside their validity window may be dispensed."""
    if status != "FINALIZED":
        raise ValueError("prescription must be finalized before dispensing")
    if today < valid_from or (valid_until is not None and today > valid_until):
        raise ValueError("prescription is outside its validity window")


def allergy_warnings(allergens: list[str], active_ingredient: str | None) -> list[str]:
    """Return recorded allergens that match the medicine's active ingredient."""
    if not active_ingredient:
        return []
    needle = active_ingredient.strip().lower()
    if not needle:
        return []
    return [a for a in allergens if needle in a.strip().lower()]


def controlled_running_balance(
    previous: Decimal, quantity_in: Decimal, quantity_out: Decimal
) -> Decimal:
    """Compute the next controlled-drug running balance with strict direction guards."""
    if quantity_in < 0 or quantity_out < 0:
        raise ValueError("controlled quantities must not be negative")
    if quantity_in > 0 and quantity_out > 0:
        raise ValueError("controlled movement must have a single direction")
    if quantity_in == 0 and quantity_out == 0:
        raise ValueError("controlled movement requires a non-zero quantity")
    balance = previous + quantity_in - quantity_out
    if balance < 0:
        raise ValueError("controlled running balance cannot be negative")
    return balance
