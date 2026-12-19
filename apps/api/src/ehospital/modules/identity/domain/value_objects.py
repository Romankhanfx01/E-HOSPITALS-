"""Value objects for the Identity domain."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Self

import argon2
from argon2.exceptions import VerificationError, VerifyMismatchError


@dataclass(frozen=True, slots=True)
class Email:
    """Email address value object with validation."""

    value: str

    def __post_init__(self) -> None:
        if not self._is_valid_email(self.value):
            raise ValueError("Invalid email format")

    @staticmethod
    def _is_valid_email(email: str) -> bool:
        # RFC 5322 compliant regex (simplified but practical)
        pattern = (
            r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@"
            r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
            r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$"
        )
        return bool(re.match(pattern, email)) and len(email) <= 254

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class Username:
    """Username value object with validation."""

    value: str

    def __post_init__(self) -> None:
        value = self.value.strip()
        if not value:
            raise ValueError("Username cannot be empty or whitespace")
        if len(value) < 3:
            raise ValueError("Username must be at least 3 characters")
        if len(value) > 50:
            raise ValueError("Username must be at most 50 characters")
        if not re.match(r"^[a-zA-Z0-9._-]+$", value):
            raise ValueError(
                "Username can only contain letters, numbers, dots, underscores and hyphens"
            )
        object.__setattr__(self, "value", value)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class PasswordHash:
    """Argon2id password hash value object."""

    value: str

    _PHID = argon2.PasswordHasher(
        time_cost=3,
        memory_cost=65536,
        parallelism=4,
        hash_len=32,
        salt_len=16,
    )

    @classmethod
    def from_plain(cls, plain: str) -> Self:
        """Hash a plain password."""
        if not plain or len(plain) < 10:
            raise ValueError("Password must be at least 10 characters")
        hashed = cls._PHID.hash(plain)
        return cls(hashed)

    def verify(self, plain: str) -> bool:
        """Verify a plain password against the hash."""
        try:
            self._PHID.verify(self.value, plain)
        except (VerifyMismatchError, VerificationError):
            return False
        return True

    def needs_rehash(self) -> bool:
        """Check if the hash needs updating to current parameters."""
        return self._PHID.check_needs_rehash(self.value)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class FailedLoginAttempts:
    """Failed login attempts counter with cap at 5."""

    value: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.value, int):
            raise ValueError("Failed login attempts must be an integer")
        if self.value < 0:
            raise ValueError("Failed login attempts cannot be negative")
        if self.value > 5:
            object.__setattr__(self, "value", 5)

    def increment(self) -> FailedLoginAttempts:
        """Increment the counter, capped at 5."""
        return FailedLoginAttempts(min(self.value + 1, 5))

    def reset(self) -> FailedLoginAttempts:
        """Reset the counter to zero."""
        return FailedLoginAttempts(0)

    def is_locked_out(self) -> bool:
        """Check if the account should be locked (5 failed attempts)."""
        return self.value >= 5


@dataclass(frozen=True, slots=True)
class Permission:
    """Permission string in resource:action format."""

    value: str

    def __post_init__(self) -> None:
        if not self.value or ":" not in self.value:
            raise ValueError("Permission must be in 'resource:action' format")
        resource, action = self.value.split(":", 1)
        if not resource or not action:
            raise ValueError("Permission must be in 'resource:action' format")
        if not re.match(r"^[a-z_]+:[a-z_]+$", self.value):
            raise ValueError("Permission must use lowercase letters and underscores only")

    @property
    def resource(self) -> str:
        return self.value.split(":", 1)[0]

    @property
    def action(self) -> str:
        return self.value.split(":", 1)[1]

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class RoleName:
    """Role name value object."""

    value: str

    def __post_init__(self) -> None:
        value = self.value.strip().lower()
        if not value:
            raise ValueError("Role name cannot be empty")
        if not re.match(r"^[a-z_]+$", value):
            raise ValueError("Role name must use lowercase letters and underscores only")
        object.__setattr__(self, "value", value)

    def __str__(self) -> str:
        return self.value
