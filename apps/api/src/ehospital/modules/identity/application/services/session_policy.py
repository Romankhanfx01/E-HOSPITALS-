"""Session activity policy (AUTH-005): idle window and absolute lifetime."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any


def as_utc(value: Any) -> datetime | None:
    """Coerce a session timestamp (datetime or epoch seconds) to aware UTC."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=UTC)
    return None


def is_session_active(
    session: Mapping[str, object],
    now: datetime,
    idle_timeout_minutes: int,
) -> bool:
    """True when the session is not revoked, not past idle and not past absolute expiry."""
    if session.get("revoked_at") is not None:
        return False
    expires_at = as_utc(session.get("expires_at"))
    if expires_at is None or expires_at <= now:
        return False
    last_used_at = as_utc(session.get("last_used_at"))
    if last_used_at is not None:
        idle_deadline = last_used_at + timedelta(minutes=idle_timeout_minutes)
        if idle_deadline <= now:
            return False
    return True
