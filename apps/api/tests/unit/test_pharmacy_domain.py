"""Unit tests for Phase 4 pharmacy domain rules (TDD-first, PHAR-002/003/004/006/010)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest

from ehospital.modules.pharmacy.domain import (
    BatchAvailability,
    allergy_warnings,
    assert_dispensing_window,
    controlled_running_balance,
    fefo_allocations,
    partial_fill_state,
)

B1 = UUID("11111111-1111-1111-1111-111111111111")
B2 = UUID("22222222-2222-2222-2222-222222222222")
B3 = UUID("33333333-3333-3333-3333-333333333333")


def _batch(batch_id: UUID, expiry: date, qty: str, status: str = "AVAILABLE") -> BatchAvailability:
    return BatchAvailability(
        batch_id=batch_id,
        batch_no=f"BATCH-{batch_id}",
        expiry_date=expiry,
        on_hand=Decimal(qty),
        status=status,
    )


def test_fefo_selects_earliest_non_expired_batch_first() -> None:
    batches = [
        _batch(B2, date(2027, 6, 1), "5"),
        _batch(B1, date(2027, 1, 1), "3"),
    ]
    allocations = fefo_allocations(batches, Decimal("4"), today=date(2026, 12, 25))
    assert [(a.batch_id, a.quantity, a.fefo_rank) for a in allocations] == [
        (B1, Decimal("3"), 1),
        (B2, Decimal("1"), 2),
    ]


def test_fefo_excludes_expired_quarantined_and_empty_batches() -> None:
    batches = [
        _batch(B1, date(2026, 12, 24), "10"),  # expired
        _batch(B2, date(2027, 5, 1), "10", "QUARANTINED"),
        _batch(B3, date(2027, 8, 1), "0"),
    ]
    with pytest.raises(ValueError, match="insufficient"):
        fefo_allocations(batches, Decimal("1"), today=date(2026, 12, 25))


def test_fefo_rejects_quantity_above_available_stock() -> None:
    batches = [_batch(B1, date(2027, 1, 1), "2"), _batch(B2, date(2027, 2, 1), "3")]
    with pytest.raises(ValueError, match="insufficient"):
        fefo_allocations(batches, Decimal("6"), today=date(2026, 12, 25))


def test_fefo_rejects_non_positive_request() -> None:
    with pytest.raises(ValueError, match="positive"):
        fefo_allocations(
            [_batch(B1, date(2027, 1, 1), "5")], Decimal("0"), today=date(2026, 12, 25)
        )


def test_partial_fill_tracks_remaining_and_closes_prescription() -> None:
    first = partial_fill_state(Decimal("30"), Decimal("12"))
    assert first.remaining == Decimal("18")
    assert first.status == "PARTIAL"
    final = partial_fill_state(Decimal("30"), Decimal("30"))
    assert final.remaining == Decimal("0")
    assert final.status == "DISPENSED"
    with pytest.raises(ValueError, match="authorized"):
        partial_fill_state(Decimal("30"), Decimal("31"))


def test_prescription_window_and_status_validation() -> None:
    assert_dispensing_window(
        "FINALIZED", date(2026, 12, 1), date(2026, 12, 31), today=date(2026, 12, 25)
    )
    with pytest.raises(ValueError, match="finalized"):
        assert_dispensing_window("DRAFT", date(2026, 12, 1), None, today=date(2026, 12, 25))
    with pytest.raises(ValueError, match="validity"):
        assert_dispensing_window(
            "FINALIZED", date(2026, 12, 1), date(2026, 12, 24), today=date(2026, 12, 25)
        )


def test_allergy_warning_matches_active_ingredient_case_insensitively() -> None:
    assert allergy_warnings(["Amoxicillin", "Dust"], "amoxicillin") == ["Amoxicillin"]
    assert allergy_warnings(["Penicillin"], "paracetamol") == []


def test_controlled_running_balance_guards_direction_and_negatives() -> None:
    assert controlled_running_balance(Decimal("10"), Decimal("3"), Decimal("0")) == Decimal("13")
    assert controlled_running_balance(Decimal("10"), Decimal("0"), Decimal("4")) == Decimal("6")
    with pytest.raises(ValueError, match="negative"):
        controlled_running_balance(Decimal("3"), Decimal("0"), Decimal("4"))
    with pytest.raises(ValueError, match="direction"):
        controlled_running_balance(Decimal("10"), Decimal("1"), Decimal("1"))
