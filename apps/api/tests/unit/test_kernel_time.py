from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from ehospital.shared.time import business_date, format_date, to_display, utc_now


def test_utc_now_is_timezone_aware() -> None:
    value = utc_now()
    assert value.tzinfo is UTC


def test_to_display_converts_to_karachi() -> None:
    value = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    displayed = to_display(value)
    assert displayed.tzinfo is not None
    assert displayed.hour == 15
    assert displayed.minute == 0


def test_to_display_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError):
        to_display(datetime(2026, 12, 18, 10, 0))


def test_to_display_rejects_non_utc_datetime() -> None:
    with pytest.raises(ValueError, match="UTC"):
        to_display(datetime(2026, 12, 18, 10, 0, tzinfo=ZoneInfo("Asia/Karachi")))


def test_format_date_uses_dd_mmm_yyyy() -> None:
    assert format_date(date(2026, 12, 18)) == "18-Dec-2026"


def test_format_date_uses_karachi_date_for_utc_datetime() -> None:
    late_utc = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)
    assert format_date(late_utc) == "19-Dec-2026"


def test_business_date_uses_karachi_date_at_utc_midnight_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ehospital.shared import time

    monkeypatch.setattr(
        time,
        "utc_now",
        lambda: datetime(2026, 12, 19, 23, 30, tzinfo=UTC),
    )
    assert business_date() == date(2026, 12, 20)
