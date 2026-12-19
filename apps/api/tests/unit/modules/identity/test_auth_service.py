"""TDD tests for AuthService application layer."""

from uuid import UUID, uuid4

import pytest

from ehospital.modules.identity.application.commands import (
    AdminResetPasswordCommand,
    BeginTOTPEnrollmentCommand,
    ChangePasswordCommand,
    DisableTOTPCommand,
    EnrollTOTPCommand,
    LoginCommand,
    LogoutCommand,
    RefreshTokenCommand,
    UnlockUserCommand,
)
from ehospital.modules.identity.application.services.auth_service import (
    AuthenticationError,
    AuthService,
)
from ehospital.modules.identity.domain.ports import (
    LoginHistoryRepository,
    SessionRepository,
    UserRepository,
    UserRoleRepository,
)
from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.user import User, UserStatus
from ehospital.modules.identity.domain.value_objects import (
    Email,
    PasswordHash,
    RoleName,
)

PASSWORD = "SecurePass123"


def make_user(username: str = "doctor.ahmed") -> User:
    return User.create(
        username=username,
        email=Email(f"{username}@hospital.pk"),
        full_name="Dr. Ahmed Khan",
        password_hash=PasswordHash.from_plain(PASSWORD),
        hospital_id=uuid4(),
        branch_id=uuid4(),
    )


class FakeUserRepo(UserRepository):
    def __init__(self, users: list[User]) -> None:
        self.users = {u.id: u for u in users}

    def add(self, user: User) -> None:
        self.users[user.id] = user

    def get(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    def get_by_username(self, username, hospital_id=None) -> User | None:
        return next(
            (
                u
                for u in self.users.values()
                if u.username == username and (hospital_id is None or u.hospital_id == hospital_id)
            ),
            None,
        )

    def get_by_email(self, email, hospital_id=None) -> User | None:
        return next(
            (
                u
                for u in self.users.values()
                if u.email == email and (hospital_id is None or u.hospital_id == hospital_id)
            ),
            None,
        )

    def list_by_hospital(self, hospital_id, branch_id=None, status=None, limit=50, offset=0):
        return list(self.users.values())[offset : offset + limit]

    def save(self, user: User) -> None:
        self.users[user.id] = user


class FakeSessionRepo(SessionRepository):
    def __init__(self) -> None:
        self.sessions: dict[UUID, dict] = {}
        self.rotations = 0

    def create_session(
        self, session_id, user_id, refresh_token_hash, user_agent, ip_address, expires_at
    ) -> UUID:
        sid = session_id
        self.sessions[sid] = {
            "id": sid,
            "user_id": str(user_id),
            "refresh_hash": refresh_token_hash,
            "active": True,
            "expires_at": expires_at,
            "revoked": False,
        }
        return sid

    def get_session(self, session_id):
        return self.sessions.get(session_id)

    def touch_session(self, session_id) -> None:
        return None

    def get_user_sessions(self, user_id, idle_timeout_minutes: int = 30):
        return [
            s for s in self.sessions.values() if s["user_id"] == str(user_id) and not s["revoked"]
        ]

    def revoke_session(self, session_id, reason: str = "logout") -> bool:
        s = self.sessions.get(session_id)
        if s and not s["revoked"]:
            s["revoked"] = True
            s["revoked_reason"] = reason
            return True
        return False

    def revoke_user_sessions(self, user_id, reason: str = "user_deactivated") -> int:
        count = 0
        for s in self.sessions.values():
            if s["user_id"] == str(user_id) and not s["revoked"]:
                s["revoked"] = True
                s["revoked_reason"] = reason
                count += 1
        return count

    def rotate_refresh_token(
        self,
        session_id,
        old_refresh_token_hash,
        new_refresh_token_hash,
        new_expires_at,
        idle_timeout_minutes: int = 30,
    ) -> str:
        s = self.sessions.get(session_id)
        if not s or s["revoked"]:
            return "invalid"
        if s["refresh_hash"] != old_refresh_token_hash:
            s["revoked"] = True
            s["revoked_reason"] = "token_reuse"
            return "reused"
        s["refresh_hash"] = new_refresh_token_hash
        s["expires_at"] = new_expires_at
        self.rotations += 1
        return "rotated"

    def validate_refresh_token(
        self, session_id, refresh_token_hash, idle_timeout_minutes=30
    ) -> bool:
        s = self.sessions.get(session_id)
        return bool(s and not s["revoked"] and s["refresh_hash"] == refresh_token_hash)


class FakeLoginHistoryRepo(LoginHistoryRepository):
    def __init__(self) -> None:
        self.records: list[dict] = []

    def record_login(self, user_id, success, ip_address, user_agent, mfa_used, failure_reason=None):
        self.records.append(
            {
                "user_id": user_id,
                "success": success,
                "failure_reason": failure_reason,
                "mfa_used": mfa_used,
            }
        )

    def get_user_history(self, user_id, limit=50, offset=0):
        return self.records[offset : offset + limit]


class FakeUserRoleRepo(UserRoleRepository):
    def __init__(self, roles: dict[UUID, list[Role]] | None = None) -> None:
        self.roles = roles or {}

    def assign(self, user_id, role_id):
        pass

    def revoke(self, user_id, role_id):
        pass

    def get_user_roles(self, user_id):
        return self.roles.get(user_id, [])

    def get_role_users(self, role_id):
        return []

    def has_role(self, user_id, role_name):
        return any(r.name == role_name for r in self.roles.get(user_id, []))


class RecordingAuditWriter:
    def __init__(self) -> None:
        self.events: list[object] = []

    def append(self, event: object) -> None:
        self.events.append(event)


def build_service(user, roles=None, password=PASSWORD, audit=None):
    user_repo = FakeUserRepo([user])
    session_repo = FakeSessionRepo()
    history_repo = FakeLoginHistoryRepo()
    role_repo = FakeUserRoleRepo(roles or {})
    service = AuthService(
        user_repo=user_repo,
        session_repo=session_repo,
        login_history_repo=history_repo,
        user_role_repo=role_repo,
        audit_writer=audit,
    )
    return service, user_repo, session_repo, history_repo


class TestLogin:
    def test_valid_credentials_issue_token_pair(self) -> None:
        user = make_user()
        service, user_repo, session_repo, history = build_service(user)
        result = service.login(LoginCommand("doctor.ahmed", PASSWORD))
        assert result.access_token
        assert result.refresh_token
        assert result.session_id in session_repo.sessions
        assert history.records[-1]["success"] is True
        assert user.failed_login_attempts.value == 0

    def test_wrong_password_increments_failed_attempts(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        with pytest.raises(AuthenticationError):
            service.login(LoginCommand("doctor.ahmed", "WrongPass1"))
        assert user.failed_login_attempts.value == 1
        assert user.status == UserStatus.ACTIVE

    def test_account_locks_after_five_failures(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        for _ in range(5):
            with pytest.raises(AuthenticationError):
                service.login(LoginCommand("doctor.ahmed", "WrongPass1"))
        assert user.status == UserStatus.LOCKED
        # Correct password no longer works
        with pytest.raises(AuthenticationError):
            service.login(LoginCommand("doctor.ahmed", PASSWORD))

    def test_login_by_email_works(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        result = service.login(LoginCommand("doctor.ahmed@hospital.pk", PASSWORD))
        assert result.access_token

    def test_unknown_user_rejected(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        with pytest.raises(AuthenticationError):
            service.login(LoginCommand("unknown.user", PASSWORD))


class TestRefreshRotation:
    def test_refresh_rotates_token(self) -> None:
        user = make_user()
        service, _, session_repo, _ = build_service(user)
        pair = service.login(LoginCommand("doctor.ahmed", PASSWORD))
        new_pair = service.refresh_token(RefreshTokenCommand(pair.refresh_token))
        assert new_pair.refresh_token != pair.refresh_token
        assert new_pair.access_token
        assert session_repo.rotations == 1

    def test_reuse_of_old_token_revokes_session(self) -> None:
        user = make_user()
        service, _, session_repo, _ = build_service(user)
        pair = service.login(LoginCommand("doctor.ahmed", PASSWORD))
        service.refresh_token(RefreshTokenCommand(pair.refresh_token))
        with pytest.raises(AuthenticationError):
            service.refresh_token(RefreshTokenCommand(pair.refresh_token))
        assert session_repo.sessions[pair.session_id]["revoked"] is True


class TestSessionManagement:
    def test_logout_revokes_session(self) -> None:
        user = make_user()
        service, _, session_repo, _ = build_service(user)
        pair = service.login(LoginCommand("doctor.ahmed", PASSWORD))
        service.logout(LogoutCommand(pair.session_id, pair.access_token))
        assert session_repo.sessions[pair.session_id]["revoked"] is True

    def test_unlock_user_restores_login(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        for _ in range(5):
            with pytest.raises(AuthenticationError):
                service.login(LoginCommand("doctor.ahmed", "WrongPass1"))
        service.unlock_user(UnlockUserCommand(user.id, uuid4()))
        assert user.status == UserStatus.ACTIVE
        result = service.login(LoginCommand("doctor.ahmed", PASSWORD))
        assert result.access_token


class TestPasswordManagement:
    def test_admin_reset_password_changes_password(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        service.admin_reset_password(AdminResetPasswordCommand(user.id, "NewSecurePass1", uuid4()))
        assert user.verify_password("NewSecurePass1") is True
        assert user.verify_password(PASSWORD) is False
        assert user.must_change_password is True

    def test_admin_reset_with_short_password_rejected(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        with pytest.raises(ValueError):
            service.admin_reset_password(AdminResetPasswordCommand(user.id, "short", uuid4()))

    def test_admin_reset_rejects_common_password(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        with pytest.raises(ValueError, match="common"):
            service.admin_reset_password(AdminResetPasswordCommand(user.id, "password123", uuid4()))

    def test_change_password_enforces_policy_and_clears_flag(self) -> None:
        user = make_user()
        user.must_change_password = True
        service, *_ = build_service(user)
        with pytest.raises(ValueError, match="common"):
            service.change_password(ChangePasswordCommand(user.id, PASSWORD, "password123"))
        service.change_password(ChangePasswordCommand(user.id, PASSWORD, "AnotherPass99"))
        assert user.verify_password("AnotherPass99") is True
        assert user.must_change_password is False


class TestTOTP:
    def test_enroll_totp_returns_dto_without_backup_codes(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        result = service.enroll_totp(EnrollTOTPCommand(user.id, PASSWORD))
        assert result.secret
        assert result.qr_code_uri
        assert not hasattr(result, "backup_codes")
        assert user.has_totp() is True

    def test_enroll_totp_requires_password(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        with pytest.raises(AuthenticationError):
            service.enroll_totp(EnrollTOTPCommand(user.id, "WrongPassword1"))
        assert user.has_totp() is False

    def test_disable_totp_requires_password_and_code(self) -> None:
        import pyotp

        user = make_user()
        service, *_ = build_service(user)
        service.enroll_totp(EnrollTOTPCommand(user.id, PASSWORD))
        code = pyotp.TOTP(user.totp_secret or "").now()
        with pytest.raises(AuthenticationError):
            service.disable_totp(DisableTOTPCommand(user.id, PASSWORD, "000000"))
        service.disable_totp(DisableTOTPCommand(user.id, PASSWORD, code))
        assert user.has_totp() is False

    def test_login_with_totp_requires_code(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        service.enroll_totp(EnrollTOTPCommand(user.id, PASSWORD))
        with pytest.raises(AuthenticationError, match="TOTP"):
            service.login(LoginCommand("doctor.ahmed", PASSWORD))


class TestSecurityHardening:
    def test_unknown_and_locked_accounts_return_same_generic_error(self) -> None:
        user = make_user()
        service, *_ = build_service(user)
        with pytest.raises(AuthenticationError) as unknown:
            service.login(LoginCommand("ghost.user", PASSWORD))
        for _ in range(5):
            with pytest.raises(AuthenticationError):
                service.login(LoginCommand("doctor.ahmed", "WrongPass1"))
        assert user.status == UserStatus.LOCKED
        with pytest.raises(AuthenticationError) as locked:
            service.login(LoginCommand("doctor.ahmed", PASSWORD))
        assert str(unknown.value) == str(locked.value) == "Invalid credentials"

    def test_lockout_emits_user_lock_audit_event(self) -> None:
        audit = RecordingAuditWriter()
        user = make_user()
        service, *_ = build_service(user, audit=audit)
        for _ in range(5):
            with pytest.raises(AuthenticationError):
                service.login(LoginCommand("doctor.ahmed", "WrongPass1"))
        actions = [e.action for e in audit.events]  # type: ignore[attr-defined]
        assert "user:lock" in actions

    def test_refresh_reuse_emits_audit_event(self) -> None:
        audit = RecordingAuditWriter()
        user = make_user()
        service, *_ = build_service(user, audit=audit)
        pair = service.login(LoginCommand("doctor.ahmed", PASSWORD))
        service.refresh_token(RefreshTokenCommand(pair.refresh_token))
        with pytest.raises(AuthenticationError):
            service.refresh_token(RefreshTokenCommand(pair.refresh_token))
        actions = [e.action for e in audit.events]  # type: ignore[attr-defined]
        assert "session:token_reuse" in actions

    def test_privileged_user_without_totp_cannot_login_until_enrolled(self) -> None:
        user = make_user()
        admin_role = Role.create(RoleName("super_admin"), "Super Admin", user.hospital_id)
        service, *_ = build_service(user, {user.id: [admin_role]})
        with pytest.raises(AuthenticationError, match="TOTP enrollment"):
            service.login(LoginCommand("doctor.ahmed", PASSWORD))
        dto = service.begin_totp_enrollment(
            BeginTOTPEnrollmentCommand("doctor.ahmed", PASSWORD, ip_address="10.0.0.9")
        )
        assert dto.secret
        import pyotp

        code = pyotp.TOTP(dto.secret).now()
        pair = service.login(LoginCommand("doctor.ahmed", PASSWORD, totp_code=code))
        assert pair.access_token
        assert pair.must_change_password is True
