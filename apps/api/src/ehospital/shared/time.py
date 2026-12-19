"""Time rules: store UTC, display Asia/Karachi, format DD-MMM-YYYY."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

KARACHI = ZoneInfo("Asia/Karachi")


def utc_now() -> datetime:
    return datetime.now(UTC)


def to_display(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamps must be timezone-aware UTC values")
    if value.utcoffset() != timedelta(0):
        raise ValueError("Timestamps must be UTC values")
    return value.astimezone(KARACHI)


def business_date(value: datetime | None = None) -> date:
    """Return the hospital business date in Asia/Karachi.

    Date-only operational facts are displayed and asserted using the same
    timezone as the product's business-time rule, rather than the host OS
    timezone or UTC's calendar date.
    """
    return to_display(value or utc_now()).date()


def format_date(value: date | datetime) -> str:
    if isinstance(value, datetime):
        value = to_display(value).date()
    return value.strftime("%d-%b-%Y")
