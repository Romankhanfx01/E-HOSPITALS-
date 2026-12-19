"""Request and response schemas for the Identity API."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    username_or_email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=200)
    totp_code: str | None = Field(default=None, max_length=6)
    hospital_id: UUID | None = None


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    access_expires_at: int
    refresh_expires_at: int
    session_id: UUID
    warnings: list[str] = []
    must_change_password: bool = False


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: str = Field(max_length=254)
    full_name: str = Field(min_length=1, max_length=180)
    password: str = Field(min_length=10, max_length=200)
    hospital_id: UUID | None = None  # ignored; tenant comes from the bearer token
    branch_id: UUID
    roles: list[str] = Field(default_factory=list)
    department_id: UUID | None = None


class UserResponse(BaseModel):
    id: UUID
    username: str
    email: str
    full_name: str
    status: str
    hospital_id: UUID
    branch_id: UUID
    has_totp: bool
    must_change_password: bool = False
    roles: list[str]
    # Server-resolved data for the shell. Defaults keep other user endpoints
    # backward-compatible; /auth/me always fills both from live DB state.
    permissions: list[str] = Field(default_factory=list)
    departments: list[str] = Field(default_factory=list)
    last_login_at: datetime | None
    created_at: datetime


class RoleRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=300)
    hospital_id: UUID | None = None
    is_system_role: bool = False


class RoleResponse(BaseModel):
    id: UUID
    name: str
    description: str
    hospital_id: UUID | None
    is_system_role: bool
    permissions: list[str]


class SetPermissionsRequest(BaseModel):
    permissions: list[str] = Field(default_factory=list)

    @field_validator("permissions")
    @classmethod
    def validate_format(cls, value: list[str]) -> list[str]:
        for permission in value:
            parts = permission.split(":")
            if len(parts) != 2 or not all(parts):
                raise ValueError("Permissions must be 'resource:action'")
        return value


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=10, max_length=200)


class SessionResponse(BaseModel):
    id: UUID
    user_id: UUID
    user_agent: str | None
    ip_address: str | None
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None


class LoginHistoryResponse(BaseModel):
    id: int
    user_id: UUID | None
    success: bool
    ip_address: str | None
    user_agent: str | None
    mfa_used: bool
    failure_reason: str | None
    occurred_at: datetime


class TOTPEnrollmentResponse(BaseModel):
    secret: str
    qr_code_uri: str


class TOTPEnrollRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    totp_code: str | None = Field(default=None, max_length=6)


class TOTPDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    totp_code: str = Field(min_length=6, max_length=6)


class BeginTOTPEnrollmentRequest(BaseModel):
    username_or_email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=200)
    hospital_id: UUID | None = None


class MessageResponse(BaseModel):
    message: str
