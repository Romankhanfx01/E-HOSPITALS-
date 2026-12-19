"""Password policy enforcement (AUTH-002).

Rules: at least 10 characters, not equal to the username, not a common or
known-breached password. Messages state the specific rule so the UI can show
an actionable reason.
"""

from __future__ import annotations

# A compact local denylist for Phase 1. A production deployment should replace
# or extend this with a breach-corpus check (HIBP k-anonymity) — tracked as an
# open question.
_COMMON_PASSWORDS: frozenset[str] = frozenset(
    {
        "password123",
        "password1",
        "common123",
        "welcome123",
        "admin123",
        "admin1234",
        "letmein123",
        "qwerty1234",
        "1234567890",
        "12345678901",
        "changeme123",
        "passw0rd12",
    }
)


class PasswordPolicy:
    """Validates a plain password against the hospital password policy."""

    MIN_LENGTH = 10

    @classmethod
    def validate(cls, password: str, username: str | None = None) -> None:
        # Specific reasons are checked before length so a short but common or
        # username-based password reports the most accurate rule (AUTH-002).
        if username and password.casefold() == username.casefold():
            raise ValueError("Password must not be equal to username")
        if password.casefold() in _COMMON_PASSWORDS:
            raise ValueError("Password is a common or breached password")
        if len(password) < cls.MIN_LENGTH:
            raise ValueError("Password is shorter than required: fewer than 10 characters")
