"""Command DTOs for Identity application layer."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class LoginCommand:
    """Command to authenticate a user."""

    username_or_email: str
    password: str
    ip_address: str | None = None
    user_agent: str | None = None
    totp_code: str | None = None
    hospital_id: UUID | None = None  # tenant scoping for login


@dataclass(frozen=True, slots=True)
class RefreshTokenCommand:
    """Command to refresh access token."""

    refresh_token: str
    ip_address: str | None = None
    user_agent: str | None = None


@dataclass(frozen=True, slots=True)
class LogoutCommand:
    """Command to logout (revoke session)."""

    session_id: UUID
    access_token: str  # for blacklisting if needed


@dataclass(frozen=True, slots=True)
class RevokeAllSessionsCommand:
    """Command to revoke all sessions for a user (admin or self)."""

    user_id: UUID
    revoked_by: UUID


@dataclass(frozen=True, slots=True)
class CreateUserCommand:
    """Command to create a new user."""

    username: str
    email: str
    full_name: str
    password: str
    hospital_id: UUID
    branch_id: UUID
    roles: list[str] | None = None  # role names
    department_id: UUID | None = None

    def __post_init__(self) -> None:
        if self.roles is None:
            object.__setattr__(self, "roles", [])


@dataclass(frozen=True, slots=True)
class ChangePasswordCommand:
    """Command to change user password."""

    user_id: UUID
    current_password: str
    new_password: str


@dataclass(frozen=True, slots=True)
class AdminResetPasswordCommand:
    """Command for admin to reset user password."""

    user_id: UUID
    new_password: str
    reset_by: UUID


@dataclass(frozen=True, slots=True)
class UnlockUserCommand:
    """Command to unlock a locked user account."""

    user_id: UUID
    unlocked_by: UUID


@dataclass(frozen=True, slots=True)
class DeactivateUserCommand:
    """Command to deactivate a user."""

    user_id: UUID
    deactivated_by: UUID


@dataclass(frozen=True, slots=True)
class EnrollTOTPCommand:
    """Command to enroll (or re-enroll) TOTP for an authenticated user.

    Requires the current password, plus the current TOTP code when the user is
    already enrolled (step-up).
    """

    user_id: UUID
    password: str
    totp_code: str | None = None


@dataclass(frozen=True, slots=True)
class BeginTOTPEnrollmentCommand:
    """Pre-authentication TOTP enrollment for a privileged user without TOTP."""

    username_or_email: str
    password: str
    hospital_id: UUID | None = None
    ip_address: str | None = None
    user_agent: str | None = None


@dataclass(frozen=True, slots=True)
class VerifyTOTPCommand:
    """Command to verify TOTP during login."""

    user_id: UUID
    code: str


@dataclass(frozen=True, slots=True)
class DisableTOTPCommand:
    """Command to disable TOTP (step-up: password + current TOTP code)."""

    user_id: UUID
    password: str
    totp_code: str | None = None


@dataclass(frozen=True, slots=True)
class CreateRoleCommand:
    """Command to create a new role."""

    name: str
    description: str
    hospital_id: UUID | None = None
    is_system_role: bool = False


@dataclass(frozen=True, slots=True)
class AssignRoleCommand:
    """Command to assign a role to a user."""

    user_id: UUID
    role_id: UUID
    assigned_by: UUID


@dataclass(frozen=True, slots=True)
class RevokeRoleCommand:
    """Command to revoke a role from a user."""

    user_id: UUID
    role_id: UUID
    revoked_by: UUID


@dataclass(frozen=True, slots=True)
class SetRolePermissionsCommand:
    """Command to set permissions for a role."""

    role_id: UUID
    permissions: list[str]  # permission strings like "patient:read"
    updated_by: UUID


@dataclass(frozen=True, slots=True)
class CreateDepartmentCommand:
    """Command to create a new department."""

    hospital_id: UUID
    branch_id: UUID
    name: str
    code: str
    description: str | None = None
    parent_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class AssignUserDepartmentCommand:
    """Command to assign a user to a department."""

    user_id: UUID
    department_id: UUID
    assigned_by: UUID
