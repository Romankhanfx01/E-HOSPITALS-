"""User domain entity and related types."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.modules.identity.domain.value_objects import (
    Email,
    FailedLoginAttempts,
    PasswordHash,
    Username,
)


class UserStatus(StrEnum):
    """User account status. Values match the database CHECK constraint."""

    ACTIVE = "ACTIVE"
    INACTIVE = "DISABLED"
    LOCKED = "LOCKED"


@dataclass(slots=True)
class User:
    """User aggregate root."""

    id: UUID
    username: Username
    email: Email
    full_name: str
    password_hash: PasswordHash
    hospital_id: UUID
    branch_id: UUID
    status: UserStatus = UserStatus.ACTIVE
    failed_login_attempts: FailedLoginAttempts = field(default_factory=FailedLoginAttempts)
    totp_secret: str | None = None
    totp_enrolled_at: datetime | None = None
    last_login_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    deactivated_at: datetime | None = None
    must_change_password: bool = False

    @classmethod
    def create(
        cls,
        username: str,
        email: Email,
        full_name: str,
        password_hash: PasswordHash,
        hospital_id: UUID,
        branch_id: UUID,
        must_change_password: bool = True,
    ) -> User:
        """Factory method to create a new user.

        Admin-created accounts must change the initial password on first login
        (AUTH-002), so the flag defaults to True.
        """
        return cls(
            id=uuid4(),
            username=Username(username),
            email=email,
            full_name=full_name.strip(),
            password_hash=password_hash,
            hospital_id=hospital_id,
            branch_id=branch_id,
            must_change_password=must_change_password,
        )

    def record_failed_login(self) -> bool:
        """Record a failed login attempt, locking the account after 5.

        Returns True when this attempt is the one that locks the account so the
        caller can audit the lockout.
        """
        if self.status == UserStatus.LOCKED:
            return False
        self.failed_login_attempts = self.failed_login_attempts.increment()
        self.updated_at = datetime.now(UTC)
        if self.failed_login_attempts.is_locked_out():
            self.status = UserStatus.LOCKED
            return True
        return False

    def record_successful_login(self) -> None:
        """Record a successful login, resetting failed attempts."""
        self.failed_login_attempts = self.failed_login_attempts.reset()
        self.last_login_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)
        if self.status == UserStatus.LOCKED:
            self.status = UserStatus.ACTIVE

    def unlock(self, by_admin_id: UUID) -> None:
        """Unlock the account (admin action)."""
        if self.status != UserStatus.LOCKED:
            raise ValueError("User is not locked")
        self.status = UserStatus.ACTIVE
        self.failed_login_attempts = self.failed_login_attempts.reset()
        self.updated_at = datetime.now(UTC)

    def can_login(self) -> bool:
        """Check if the user can attempt login."""
        return self.status == UserStatus.ACTIVE

    def enroll_totp(self) -> str:
        """Enroll TOTP, generating a new secret."""
        import base64
        import secrets

        secret = base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")
        self.totp_secret = secret
        self.totp_enrolled_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)
        return secret

    def disable_totp(self) -> None:
        """Disable TOTP for this user."""
        self.totp_secret = None
        self.totp_enrolled_at = None
        self.updated_at = datetime.now(UTC)

    def has_totp(self) -> bool:
        """Check if user has TOTP enrolled."""
        return self.totp_secret is not None

    def deactivate(self) -> None:
        """Deactivate the user (admin action)."""
        self.status = UserStatus.INACTIVE
        self.deactivated_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def change_password(
        self, new_password_hash: PasswordHash, *, must_change: bool = False
    ) -> None:
        """Change the user's password and clear the first-login change flag."""
        self.password_hash = new_password_hash
        self.must_change_password = must_change
        self.updated_at = datetime.now(UTC)

    def update_profile(self, full_name: str | None = None, email: Email | None = None) -> None:
        """Update user profile."""
        if full_name is not None:
            self.full_name = full_name.strip()
        if email is not None:
            self.email = email
        self.updated_at = datetime.now(UTC)

    def verify_password(self, plain: str) -> bool:
        """Verify a plain password against the stored hash."""
        return self.password_hash.verify(plain)

    def verify_totp(self, code: str) -> bool:
        """Verify a TOTP code."""
        if not self.totp_secret:
            return False
        import pyotp

        totp = pyotp.TOTP(self.totp_secret)
        return totp.verify(code, valid_window=1)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, User):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
