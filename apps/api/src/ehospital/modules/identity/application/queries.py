"""Query DTOs for Identity application layer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True, slots=True)
class UserDTO:
    """User data transfer object."""

    id: UUID
    username: str
    email: str
    full_name: str
    status: str
    hospital_id: UUID
    branch_id: UUID
    has_totp: bool
    last_login_at: datetime | None
    created_at: datetime
    roles: list[str]
    department_id: UUID | None = None
    department_name: str | None = None


@dataclass(frozen=True, slots=True)
class RoleDTO:
    """Role data transfer object."""

    id: UUID
    name: str
    description: str
    hospital_id: UUID | None
    is_system_role: bool
    permissions: list[str]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SessionDTO:
    """Session data transfer object."""

    id: UUID
    user_id: UUID
    user_agent: str | None
    ip_address: str | None
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None


@dataclass(frozen=True, slots=True)
class LoginHistoryDTO:
    """Login history data transfer object."""

    id: UUID
    user_id: UUID
    success: bool
    ip_address: str | None
    user_agent: str | None
    mfa_used: bool
    failure_reason: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class DepartmentDTO:
    """Department data transfer object."""

    id: UUID
    hospital_id: UUID
    name: str
    code: str
    description: str | None
    is_active: bool
    parent_id: UUID | None
    parent_name: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class TokenPair:
    """Access and refresh token pair."""

    access_token: str
    refresh_token: str
    access_expires_at: int  # unix timestamp
    refresh_expires_at: int  # unix timestamp
    session_id: UUID
    warnings: tuple[str, ...] = ()
    must_change_password: bool = False


@dataclass(frozen=True, slots=True)
class TOTPEnrollmentDTO:
    """TOTP enrollment data (no backup codes are issued or stored)."""

    secret: str
    qr_code_uri: str


@dataclass(frozen=True, slots=True)
class PaginatedResult:
    """Paginated result wrapper."""

    items: list[Any]
    total: int
    limit: int
    offset: int
