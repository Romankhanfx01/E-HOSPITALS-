"""Authentication application service."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from typing import Any
from uuid import UUID, uuid4

import jwt
import pyotp

from ehospital.config.settings import get_settings
from ehospital.modules.identity.application.actor import PRIVILEGED_ROLE_CODES
from ehospital.modules.identity.application.commands import (
    AdminResetPasswordCommand,
    BeginTOTPEnrollmentCommand,
    ChangePasswordCommand,
    DisableTOTPCommand,
    EnrollTOTPCommand,
    LoginCommand,
    LogoutCommand,
    RefreshTokenCommand,
    RevokeAllSessionsCommand,
    UnlockUserCommand,
    VerifyTOTPCommand,
)
from ehospital.modules.identity.application.queries import TokenPair, TOTPEnrollmentDTO
from ehospital.modules.identity.application.services.session_policy import as_utc
from ehospital.modules.identity.domain.password_policy import PasswordPolicy
from ehospital.modules.identity.domain.ports import (
    LoginHistoryRepository,
    SessionRepository,
    UserRepository,
    UserRoleRepository,
)
from ehospital.modules.identity.domain.user import User, UserStatus
from ehospital.modules.identity.domain.value_objects import Email, PasswordHash, Username
from ehospital.shared.audit import AuditEvent, AuditWriter
from ehospital.shared.correlation import get_correlation_id
from ehospital.shared.rate_limit import RateLimiter
from ehospital.shared.time import utc_now

PRIVILEGED_ROLES = PRIVILEGED_ROLE_CODES
NIL_UUID = UUID(int=0)


class AuthenticationError(Exception):
    """Raised when authentication or session validation fails."""


class RateLimitExceededError(AuthenticationError):
    """Raised when the login rate limit is exceeded (AUTH-010)."""


@lru_cache(maxsize=1)
def _dummy_password_hash() -> PasswordHash:
    """A real Argon2id hash used to equalise timing for unknown usernames."""
    return PasswordHash.from_plain("Dummy-Password-For-Timing-Equalisation-1")


def _correlation_uuid() -> str:
    value = get_correlation_id()
    try:
        UUID(value)
    except ValueError:
        return str(uuid4())
    return value


@dataclass(slots=True)
class AuthService:
    """Authentication service handling login, tokens, MFA and sessions."""

    user_repo: UserRepository
    session_repo: SessionRepository
    login_history_repo: LoginHistoryRepository
    user_role_repo: UserRoleRepository
    rate_limiter: RateLimiter | None = None
    audit_writer: AuditWriter | None = None
    idle_timeout_minutes: int = 30
    absolute_session_hours: int = 12

    ACCESS_TOKEN_TTL_MINUTES = 15
    REFRESH_TOKEN_TTL_DAYS = 30
    JWT_ALGORITHM = "HS256"
    MAX_FAILED_ATTEMPTS = 5

    def _get_jwt_secret(self) -> str:
        return get_settings().jwt_secret_key

    def _create_access_token(self, user: User, session_id: UUID) -> str:
        now = utc_now()
        roles = [r.name.value for r in self.user_role_repo.get_user_roles(user.id)]
        payload = {
            "sub": str(user.id),
            "session_id": str(session_id),
            "username": user.username.value,
            "roles": roles,
            "hospital_id": str(user.hospital_id),
            "branch_id": str(user.branch_id),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=self.ACCESS_TOKEN_TTL_MINUTES)).timestamp()),
            "type": "access",
        }
        return jwt.encode(payload, self._get_jwt_secret(), algorithm=self.JWT_ALGORITHM)

    def _create_refresh_token(self, session_id: UUID) -> str:
        now = utc_now()
        payload = {
            "jti": str(uuid4()),
            "session_id": str(session_id),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(days=self.REFRESH_TOKEN_TTL_DAYS)).timestamp()),
            "type": "refresh",
        }
        return jwt.encode(payload, self._get_jwt_secret(), algorithm=self.JWT_ALGORITHM)

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def _find_user(self, identifier: str, hospital_id: UUID | None = None) -> User | None:
        if "@" in identifier:
            try:
                return self.user_repo.get_by_email(Email(identifier), hospital_id)
            except ValueError:
                return None
        try:
            return self.user_repo.get_by_username(Username(identifier), hospital_id)
        except ValueError:
            return None

    def _record_failure(
        self,
        user_id: UUID | None,
        cmd: object,
        reason: str,
        mfa_used: bool = False,
    ) -> None:
        self.login_history_repo.record_login(
            user_id=user_id,
            success=False,
            ip_address=getattr(cmd, "ip_address", None),
            user_agent=getattr(cmd, "user_agent", None),
            mfa_used=mfa_used,
            failure_reason=reason,
        )

    def _audit(
        self,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        actor_id: UUID | None,
        hospital_id: UUID | None,
        branch_id: UUID | None = None,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
        reason: str | None = None,
    ) -> None:
        if self.audit_writer is None:
            return
        self.audit_writer.append(
            AuditEvent(
                actor=str(actor_id or NIL_UUID),
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                before=before,
                after=after,
                reason=reason,
                correlation_id=_correlation_uuid(),
                hospital_id=hospital_id,
                branch_id=branch_id,
            )
        )

    def _verify_dummy(self, password: str) -> None:
        _dummy_password_hash().verify(password)

    def _roles_for(self, user: User) -> list[str]:
        return [r.name.value for r in self.user_role_repo.get_user_roles(user.id)]

    def _register_password_failure(self, user: User, cmd: object) -> None:
        locked_now = user.record_failed_login()
        self.user_repo.save(user)
        self._record_failure(user.id, cmd, "invalid_password")
        if locked_now:
            self._audit(
                action="user:lock",
                entity_type="users",
                entity_id=user.id,
                actor_id=user.id,
                hospital_id=user.hospital_id,
                branch_id=user.branch_id,
                after={
                    "status": UserStatus.LOCKED.value,
                    "failed_login_attempts": user.failed_login_attempts.value,
                },
                reason="five failed logins",
            )

    def login(self, cmd: LoginCommand) -> TokenPair:
        """Authenticate a user and issue a token pair."""
        # Rate limit per client IP (AUTH-010).
        if self.rate_limiter is not None:
            key = f"login:{cmd.ip_address or 'unknown'}"
            if not self.rate_limiter.allow(key):
                self._record_failure(None, cmd, "rate_limited")
                raise RateLimitExceededError("Too many login attempts; try again later")

        user = self._find_user(cmd.username_or_email, cmd.hospital_id)
        if user is None:
            # Equalise timing with a real Argon2id verification for unknown users.
            self._verify_dummy(cmd.password)
            self._record_failure(None, cmd, "user_not_found")
            raise AuthenticationError("Invalid credentials")

        if not user.verify_password(cmd.password):
            self._register_password_failure(user, cmd)
            raise AuthenticationError("Invalid credentials")

        # Locked and disabled accounts return the same generic message as bad
        # credentials so the response cannot be used to probe account status.
        if not user.can_login():
            reason = "account_locked" if user.status == UserStatus.LOCKED else "account_inactive"
            self._record_failure(user.id, cmd, reason)
            raise AuthenticationError("Invalid credentials")

        roles = self._roles_for(user)
        privileged = any(role in PRIVILEGED_ROLES for role in roles)

        if user.has_totp():
            if not cmd.totp_code:
                self._record_failure(user.id, cmd, "totp_required")
                raise AuthenticationError("TOTP code required")
            if not user.verify_totp(cmd.totp_code):
                self._record_failure(user.id, cmd, "invalid_totp", mfa_used=True)
                self._audit(
                    action="auth:mfa_failed",
                    entity_type="users",
                    entity_id=user.id,
                    actor_id=user.id,
                    hospital_id=user.hospital_id,
                    branch_id=user.branch_id,
                    reason="invalid_totp",
                )
                raise AuthenticationError("Invalid TOTP code")
        elif privileged:
            # AUTH-004: TOTP is mandatory for Super Admin and Hospital Admin.
            self._record_failure(user.id, cmd, "totp_enrollment_required")
            raise AuthenticationError(
                "TOTP enrollment is required for this role; use /api/v1/auth/totp/enroll/begin"
            )

        user.record_successful_login()
        self.user_repo.save(user)

        # Shared-account detection (RBAC-003): warn on a second concurrent session.
        warnings: list[str] = []
        if self.session_repo.get_user_sessions(user.id, self.idle_timeout_minutes):
            warnings.append(
                "This account already has an active session; shared accounts are not permitted"
            )
            self._audit(
                action="session:concurrent_warning",
                entity_type="sessions",
                entity_id=user.id,
                actor_id=user.id,
                hospital_id=user.hospital_id,
                branch_id=user.branch_id,
                after={"message": "shared accounts are not permitted"},
            )

        session_id = uuid4()
        refresh_token = self._create_refresh_token(session_id)
        expires_at = int((utc_now() + timedelta(hours=self.absolute_session_hours)).timestamp())
        self.session_repo.create_session(
            session_id=session_id,
            user_id=user.id,
            refresh_token_hash=self._hash_token(refresh_token),
            user_agent=cmd.user_agent,
            ip_address=cmd.ip_address,
            expires_at=expires_at,
        )
        self.login_history_repo.record_login(
            user_id=user.id,
            success=True,
            ip_address=cmd.ip_address,
            user_agent=cmd.user_agent,
            mfa_used=user.has_totp(),
        )
        self._audit(
            action="auth:login",
            entity_type="users",
            entity_id=user.id,
            actor_id=user.id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
            after={
                "ip_address": cmd.ip_address,
                "user_agent": cmd.user_agent,
                "mfa_used": user.has_totp(),
            },
        )
        return TokenPair(
            access_token=self._create_access_token(user, session_id),
            refresh_token=refresh_token,
            access_expires_at=int(
                (utc_now() + timedelta(minutes=self.ACCESS_TOKEN_TTL_MINUTES)).timestamp()
            ),
            refresh_expires_at=expires_at,
            session_id=session_id,
            warnings=tuple(warnings),
            must_change_password=user.must_change_password,
        )

    def refresh_token(self, cmd: RefreshTokenCommand) -> TokenPair:
        """Rotate a refresh token and issue a new access token."""
        try:
            payload = jwt.decode(
                cmd.refresh_token,
                self._get_jwt_secret(),
                algorithms=[self.JWT_ALGORITHM],
            )
            if payload.get("type") != "refresh":
                raise AuthenticationError("Invalid token type")
            session_id = UUID(payload["session_id"])
        except jwt.InvalidTokenError as exc:
            raise AuthenticationError("Invalid refresh token") from exc
        except (KeyError, ValueError) as exc:
            raise AuthenticationError("Invalid refresh token") from exc

        new_refresh_token = self._create_refresh_token(session_id)
        new_expires_at = int((utc_now() + timedelta(days=self.REFRESH_TOKEN_TTL_DAYS)).timestamp())
        outcome = self.session_repo.rotate_refresh_token(
            session_id=session_id,
            old_refresh_token_hash=self._hash_token(cmd.refresh_token),
            new_refresh_token_hash=self._hash_token(new_refresh_token),
            new_expires_at=new_expires_at,
            idle_timeout_minutes=self.idle_timeout_minutes,
        )
        if outcome == "reused":
            self._record_failure(None, cmd, "refresh_token_reuse")
            session = self.session_repo.get_session(session_id)
            user_id = _session_uuid(session, "user_id")
            hospital_id = _session_uuid(session, "hospital_id")
            self._audit(
                action="session:token_reuse",
                entity_type="sessions",
                entity_id=session_id,
                actor_id=user_id,
                hospital_id=hospital_id,
                after={"revoked": "session_family"},
                reason="refresh token reuse",
            )
            raise AuthenticationError("Token reuse detected - session revoked")
        if outcome != "rotated":
            raise AuthenticationError("Invalid or expired refresh token")

        session = self.session_repo.get_session(session_id)
        if not session:
            raise AuthenticationError("Session not found")
        user = self.user_repo.get(UUID(str(session["user_id"])))
        if not user or not user.can_login():
            raise AuthenticationError("User not found or inactive")

        expires_at_dt = as_utc(session.get("expires_at"))
        effective_expiry = int(expires_at_dt.timestamp()) if expires_at_dt else new_expires_at
        return TokenPair(
            access_token=self._create_access_token(user, session_id),
            refresh_token=new_refresh_token,
            access_expires_at=int(
                (utc_now() + timedelta(minutes=self.ACCESS_TOKEN_TTL_MINUTES)).timestamp()
            ),
            refresh_expires_at=effective_expiry,
            session_id=session_id,
            must_change_password=user.must_change_password,
        )

    def logout(self, cmd: LogoutCommand) -> None:
        """Revoke a session server-side."""
        self.session_repo.revoke_session(cmd.session_id, reason="logout")

    def revoke_all_sessions(self, cmd: RevokeAllSessionsCommand) -> int:
        """Revoke all sessions for a user."""
        return self.session_repo.revoke_user_sessions(cmd.user_id, reason="revoke_all")

    def change_password(self, cmd: ChangePasswordCommand) -> None:
        """Change the password after verifying the current one (AUTH-002 policy)."""
        user = self.user_repo.get(cmd.user_id)
        if not user:
            raise AuthenticationError("User not found")
        if not user.verify_password(cmd.current_password):
            raise AuthenticationError("Current password is incorrect")
        PasswordPolicy.validate(cmd.new_password, username=user.username.value)
        user.change_password(PasswordHash.from_plain(cmd.new_password), must_change=False)
        self.user_repo.save(user)
        self._audit(
            action="user:change_password",
            entity_type="users",
            entity_id=user.id,
            actor_id=user.id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
        )

    def admin_reset_password(self, cmd: AdminResetPasswordCommand) -> None:
        """Admin-initiated password reset; forces change on next login and revokes sessions."""
        user = self.user_repo.get(cmd.user_id)
        if not user:
            raise AuthenticationError("User not found")
        PasswordPolicy.validate(cmd.new_password, username=user.username.value)
        user.change_password(PasswordHash.from_plain(cmd.new_password), must_change=True)
        self.user_repo.save(user)
        self.session_repo.revoke_user_sessions(cmd.user_id, reason="admin_reset")
        self._audit(
            action="user:reset_password",
            entity_type="users",
            entity_id=user.id,
            actor_id=cmd.reset_by,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
        )

    def unlock_user(self, cmd: UnlockUserCommand) -> None:
        """Unlock a locked account."""
        user = self.user_repo.get(cmd.user_id)
        if not user:
            raise AuthenticationError("User not found")
        if user.status != UserStatus.LOCKED:
            raise AuthenticationError("User is not locked")
        user.unlock(cmd.unlocked_by)
        self.user_repo.save(user)
        self._audit(
            action="user:unlock",
            entity_type="users",
            entity_id=user.id,
            actor_id=cmd.unlocked_by,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
            after={"status": user.status.value},
        )

    @staticmethod
    def _provisioning_uri(secret: str, account_name: str) -> str:
        totp = pyotp.TOTP(secret)
        return totp.provisioning_uri(name=account_name, issuer_name="E-Hospital")

    def begin_totp_enrollment(self, cmd: BeginTOTPEnrollmentCommand) -> TOTPEnrollmentDTO:
        """Pre-authentication enrollment for a privileged user without TOTP.

        Verifies the password first (same rate limit and lockout rules as
        login), then provisions a secret so the user can complete a TOTP login.
        """
        if self.rate_limiter is not None:
            key = f"login:{cmd.ip_address or 'unknown'}"
            if not self.rate_limiter.allow(key):
                self._record_failure(None, cmd, "rate_limited")
                raise RateLimitExceededError("Too many attempts; try again later")
        user = self._find_user(cmd.username_or_email, cmd.hospital_id)
        if user is None:
            self._verify_dummy(cmd.password)
            self._record_failure(None, cmd, "user_not_found")
            raise AuthenticationError("Invalid credentials")
        if not user.verify_password(cmd.password):
            self._register_password_failure(user, cmd)
            raise AuthenticationError("Invalid credentials")
        if not user.can_login():
            reason = "account_locked" if user.status == UserStatus.LOCKED else "account_inactive"
            self._record_failure(user.id, cmd, reason)
            raise AuthenticationError("Invalid credentials")
        if user.has_totp():
            raise AuthenticationError(
                "TOTP is already enrolled; sign in and re-enroll with step-up verification"
            )
        secret = user.enroll_totp()
        self.user_repo.save(user)
        self._audit(
            action="auth:totp_enrollment_started",
            entity_type="users",
            entity_id=user.id,
            actor_id=user.id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
        )
        return TOTPEnrollmentDTO(
            secret=secret,
            qr_code_uri=self._provisioning_uri(secret, user.email.value),
        )

    def enroll_totp(self, cmd: EnrollTOTPCommand) -> TOTPEnrollmentDTO:
        """Enroll or re-enroll TOTP for an authenticated user (step-up required)."""
        user = self.user_repo.get(cmd.user_id)
        if not user:
            raise AuthenticationError("User not found")
        if not user.verify_password(cmd.password):
            raise AuthenticationError("Password is incorrect")
        if user.has_totp() and (not cmd.totp_code or not user.verify_totp(cmd.totp_code)):
            raise AuthenticationError("Current TOTP code is required to re-enroll")
        secret = user.enroll_totp()
        self.user_repo.save(user)
        self._audit(
            action="auth:totp_enrolled",
            entity_type="users",
            entity_id=user.id,
            actor_id=user.id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
        )
        return TOTPEnrollmentDTO(
            secret=secret,
            qr_code_uri=self._provisioning_uri(secret, user.email.value),
        )

    def verify_totp(self, cmd: VerifyTOTPCommand) -> bool:
        user = self.user_repo.get(cmd.user_id)
        if not user:
            raise AuthenticationError("User not found")
        return user.verify_totp(cmd.code)

    def disable_totp(self, cmd: DisableTOTPCommand) -> None:
        """Disable TOTP after password + TOTP step-up; forbidden for privileged roles."""
        user = self.user_repo.get(cmd.user_id)
        if not user:
            raise AuthenticationError("User not found")
        if not user.has_totp():
            raise AuthenticationError("TOTP is not enrolled")
        if not user.verify_password(cmd.password):
            raise AuthenticationError("Password is incorrect")
        if not cmd.totp_code or not user.verify_totp(cmd.totp_code):
            raise AuthenticationError("Current TOTP code is required")
        if any(role in PRIVILEGED_ROLES for role in self._roles_for(user)):
            raise AuthenticationError("TOTP is mandatory for this role")
        user.disable_totp()
        self.user_repo.save(user)
        self._audit(
            action="auth:totp_disabled",
            entity_type="users",
            entity_id=user.id,
            actor_id=user.id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
        )


def _session_uuid(session: dict[str, Any] | None, key: str) -> UUID | None:
    if not session:
        return None
    value = session.get(key)
    if value is None:
        return None
    try:
        return UUID(str(value))
    except ValueError:
        return None
