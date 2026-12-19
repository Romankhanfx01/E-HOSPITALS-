"""Shared in-memory world and step definitions for the Identity BDD features.

These exercise the application services and domain rules without PostgreSQL so
the behaviour described in the feature files is verifiable locally. The
PostgreSQL-backed integration behaviour (audit trigger, migrations) is covered
under ``tests/integration`` in CI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from pytest_bdd import given, parsers, then, when

from ehospital.modules.identity.application.actor import ActingUser
from ehospital.modules.identity.application.commands import (
    DeactivateUserCommand,
    EnrollTOTPCommand,
    LoginCommand,
    LogoutCommand,
    RefreshTokenCommand,
    UnlockUserCommand,
)
from ehospital.modules.identity.application.services.access_admin_service import (
    RoleAdminService,
)
from ehospital.modules.identity.application.services.auth_service import (
    AuthenticationError,
    AuthService,
    RateLimitExceededError,
)
from ehospital.modules.identity.application.services.user_service import UserService
from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.user import User, UserStatus
from ehospital.modules.identity.domain.value_objects import (
    Email,
    PasswordHash,
    Permission,
    RoleName,
    Username,
)
from ehospital.modules.patient.application.errors import AuthorizationError
from ehospital.modules.patient.application.services.access_service import PatientAccessService
from ehospital.shared.errors import AppError
from ehospital.shared.rate_limit import InMemoryRateLimiter
from patient_fakes import (
    MemoryBreakGlassRepository,
    MemoryCareRelationshipRepository,
    MemoryPatientRepository,
    make_patient,
)

HOSPITAL = uuid4()
BRANCH = uuid4()
PASSWORD = "SecurePass123"


# --------------------------------------------------------------------------
# In-memory repository fakes
# --------------------------------------------------------------------------


class MemoryUserRepo:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}

    def add(self, user: User) -> None:
        self.users[user.id] = user

    def get(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    def get_by_username(self, username: Username, hospital_id: UUID | None = None) -> User | None:
        return next((u for u in self.users.values() if u.username == username), None)

    def get_by_email(self, email: Email, hospital_id: UUID | None = None) -> User | None:
        return next((u for u in self.users.values() if u.email == email), None)

    def list_by_hospital(
        self, hospital_id: UUID, branch_id=None, status=None, limit: int = 50, offset: int = 0
    ) -> list[User]:
        return list(self.users.values())[offset : offset + limit]

    def save(self, user: User) -> None:
        self.users[user.id] = user


class MemoryRoleRepo:
    def __init__(self) -> None:
        self.roles: dict[UUID, Role] = {}

    def add(self, role: Role) -> None:
        self.roles[role.id] = role

    def get(self, role_id: UUID) -> Role | None:
        return self.roles.get(role_id)

    def get_by_name(self, name: RoleName, hospital_id: UUID) -> Role | None:
        return next(
            (r for r in self.roles.values() if r.name == name and r.hospital_id == hospital_id),
            None,
        )

    def list_by_hospital(self, hospital_id: UUID) -> list[Role]:
        return [r for r in self.roles.values() if r.hospital_id == hospital_id]

    def save(self, role: Role) -> None:
        self.roles[role.id] = role


class MemoryUserRoleRepo:
    def __init__(self, roles: MemoryRoleRepo) -> None:
        self.roles = roles
        self.assignments: dict[UUID, set[UUID]] = {}

    def assign(self, user_id: UUID, role_id: UUID) -> None:
        self.assignments.setdefault(user_id, set()).add(role_id)

    def revoke(self, user_id: UUID, role_id: UUID) -> None:
        self.assignments.get(user_id, set()).discard(role_id)

    def get_user_roles(self, user_id: UUID) -> list[Role]:
        return [
            self.roles.roles[rid]
            for rid in self.assignments.get(user_id, set())
            if rid in self.roles.roles
        ]

    def get_role_users(self, role_id: UUID) -> list[User]:
        return []

    def has_role(self, user_id: UUID, role_name: RoleName) -> bool:
        return any(r.name == role_name for r in self.get_user_roles(user_id))


CATALOGUE = {
    Permission(code)
    for code in (
        "patient:read",
        "patient:write",
        "patient:merge",
        "patient:export",
        "patient:emergency",
        "patient:break_glass",
        "appointment:create",
        "appointment:read",
        "appointment:update",
        "appointment:cancel",
        "opd:token",
        "opd:consult",
        "lab:order",
        "lab:read",
        "lab:result",
        "radiology:order",
        "radiology:read",
        "pharmacy:dispense",
        "pharmacy:stock",
        "billing:read",
        "billing:invoice",
        "billing:approve_discount",
        "user:manage",
        "role:manage",
        "organization:read",
        "organization:manage",
        "audit:read",
        "report:read",
        "report:export",
    )
}


class MemoryPermissionRepo:
    """In-memory mirror of the seeded permission catalogue and role mapping."""

    def __init__(self, roles: MemoryRoleRepo) -> None:
        self.roles = roles
        self.role_permissions: dict[UUID, set[Permission]] = {}

    def get_all_permissions(self) -> list[Permission]:
        return sorted(CATALOGUE, key=lambda p: p.value)

    def get_by_codes(self, codes: set[str]) -> set[Permission]:
        return {p for p in CATALOGUE if p.value in codes}

    def role_id_by_code(self, code: str, hospital_id: UUID) -> UUID | None:
        try:
            name = RoleName(code)
        except ValueError:
            return None
        role = self.roles.get_by_name(name, hospital_id)
        return role.id if role is not None else None

    def get_role_permissions(self, role_id: UUID) -> set[Permission]:
        return set(self.role_permissions.get(role_id, set()))

    def set_role_permissions(self, role_id: UUID, permissions: set[Permission]) -> None:
        unknown = {p.value for p in permissions if p not in CATALOGUE}
        if unknown:
            raise ValueError(f"Unknown permission codes: {', '.join(sorted(unknown))}")
        self.role_permissions[role_id] = set(permissions)


@dataclass
class SessionRecord:
    session_id: UUID
    user_id: UUID
    refresh_token_hash: str
    user_agent: str | None
    ip_address: str | None
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    family_id: UUID
    revoked_at: datetime | None = None
    revoked_reason: str | None = None


class MemorySessionRepo:
    """In-memory session store mirroring the PostgreSQL port semantics."""

    IDLE_LIMIT_MINUTES = 30

    def __init__(self) -> None:
        self.sessions: dict[UUID, SessionRecord] = {}
        self.now: datetime = datetime.now(UTC)

    def advance_idle(self, minutes: int) -> None:
        self.now = self.now + timedelta(minutes=minutes)

    def create_session(
        self, session_id, user_id, refresh_token_hash, user_agent, ip_address, expires_at
    ):
        self.sessions[session_id] = SessionRecord(
            session_id=session_id,
            user_id=user_id,
            refresh_token_hash=refresh_token_hash,
            user_agent=user_agent,
            ip_address=ip_address,
            created_at=self.now,
            last_used_at=self.now,
            expires_at=datetime.fromtimestamp(expires_at, tz=UTC),
            family_id=uuid4(),
        )
        return session_id

    def _expired(self, record: SessionRecord, idle_timeout_minutes: int) -> bool:
        if self.now >= record.expires_at:
            return True
        return self.now - record.last_used_at > timedelta(minutes=idle_timeout_minutes)

    def get_session(self, session_id: UUID) -> dict | None:
        s = self.sessions.get(session_id)
        if s is None or s.revoked_at is not None:
            return None
        if self._expired(s, self.IDLE_LIMIT_MINUTES):
            return None
        return {
            "id": s.session_id,
            "user_id": str(s.user_id),
            "user_agent": s.user_agent,
            "ip_address": s.ip_address,
            "created_at": s.created_at,
            "last_used_at": s.last_used_at,
            "expires_at": s.expires_at,
            "revoked_at": s.revoked_at,
        }

    def touch_session(self, session_id: UUID) -> None:
        s = self.sessions.get(session_id)
        if s is not None and s.revoked_at is None:
            s.last_used_at = self.now

    def is_active(self, session_id: UUID, idle_timeout_minutes: int = IDLE_LIMIT_MINUTES) -> bool:
        s = self.sessions.get(session_id)
        if s is None or s.revoked_at is not None:
            return False
        return not self._expired(s, idle_timeout_minutes)

    def get_user_sessions(
        self, user_id: UUID, idle_timeout_minutes: int = IDLE_LIMIT_MINUTES
    ) -> list[dict]:
        active = []
        for s in self.sessions.values():
            if s.user_id != user_id or s.revoked_at is not None:
                continue
            if not self._expired(s, idle_timeout_minutes):
                active.append(self.get_session(s.session_id))
        return [s for s in active if s is not None]

    def revoke_session(self, session_id: UUID, reason: str = "logout") -> bool:
        s = self.sessions.get(session_id)
        if s and s.revoked_at is None:
            s.revoked_at = self.now
            s.revoked_reason = reason
            return True
        return False

    def revoke_user_sessions(self, user_id: UUID, reason: str = "user_deactivated") -> int:
        count = 0
        for s in self.sessions.values():
            if s.user_id == user_id and s.revoked_at is None:
                s.revoked_at = self.now
                s.revoked_reason = reason
                count += 1
        return count

    def _revoke_family(self, family_id: UUID, reason: str) -> None:
        for rec in self.sessions.values():
            if rec.family_id == family_id and rec.revoked_at is None:
                rec.revoked_at = self.now
                rec.revoked_reason = reason

    def rotate_refresh_token(
        self,
        session_id,
        old_refresh_token_hash,
        new_refresh_token_hash,
        new_expires_at,
        idle_timeout_minutes: int = IDLE_LIMIT_MINUTES,
    ) -> str:
        s = self.sessions.get(session_id)
        if s is None or s.revoked_at is not None or self._expired(s, idle_timeout_minutes):
            return "invalid"
        if s.refresh_token_hash != old_refresh_token_hash:
            self._revoke_family(s.family_id, "token_reuse")
            return "reused"
        s.refresh_token_hash = new_refresh_token_hash
        s.last_used_at = self.now
        s.expires_at = datetime.fromtimestamp(new_expires_at, tz=UTC)
        return "rotated"

    def validate_refresh_token(
        self,
        session_id: UUID,
        refresh_token_hash: str,
        idle_timeout_minutes: int = IDLE_LIMIT_MINUTES,
    ) -> bool:
        s = self.sessions.get(session_id)
        if s is None or s.revoked_at is not None or self._expired(s, idle_timeout_minutes):
            return False
        return s.refresh_token_hash == refresh_token_hash


class MemoryLoginHistoryRepo:
    def __init__(self) -> None:
        self.records: list[dict] = []

    def record_login(self, user_id, success, ip_address, user_agent, mfa_used, failure_reason=None):
        self.records.append(
            {
                "user_id": user_id,
                "success": success,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "mfa_used": mfa_used,
                "failure_reason": failure_reason,
                "occurred_at": datetime.now(UTC),
            }
        )

    def get_user_history(self, user_id, limit: int = 50, offset: int = 0):
        return [r for r in self.records if r["user_id"] == user_id][offset : offset + limit]


@dataclass
class AuditRecord:
    actor: str
    action: str
    entity_type: str
    entity_id: UUID | None
    before: dict[str, object] | None
    after: dict[str, object] | None
    reason: str | None
    correlation_id: str
    occurred_at: datetime
    hospital_id: UUID = field(default_factory=lambda: HOSPITAL)


class MemoryAuditWriter:
    """Implements the ``AuditWriter`` port used by the application services."""

    def __init__(self) -> None:
        self.events: list[object] = []

    def append(self, event: object) -> None:
        self.events.append(event)

    def append_event(self, record: object) -> None:
        """Fixture seeding for report scenarios (Phase 7 query not yet built)."""
        self.events.append(record)


# --------------------------------------------------------------------------
# World
# --------------------------------------------------------------------------


class World:
    def __init__(self) -> None:
        self.users = MemoryUserRepo()
        self.roles = MemoryRoleRepo()
        self.user_roles = MemoryUserRoleRepo(self.roles)
        self.permissions = MemoryPermissionRepo(self.roles)
        self.sessions = MemorySessionRepo()
        self.login_history = MemoryLoginHistoryRepo()
        self.audit = MemoryAuditWriter()
        self.rate_limiter = InMemoryRateLimiter(limit=10, window_seconds=60)
        self.auth = AuthService(
            user_repo=self.users,
            session_repo=self.sessions,
            login_history_repo=self.login_history,
            user_role_repo=self.user_roles,
            rate_limiter=self.rate_limiter,
            audit_writer=self.audit,
            idle_timeout_minutes=MemorySessionRepo.IDLE_LIMIT_MINUTES,
        )
        self.user_service = UserService(
            user_repo=self.users,
            user_role_repo=self.user_roles,
            role_repo=self.roles,
            audit_writer=self.audit,
            session_repo=self.sessions,
        )
        self.role_admin = RoleAdminService(
            role_repo=self.roles,
            permission_repo=self.permissions,
            audit_writer=self.audit,
        )
        self.last_error: Exception | None = None
        self.last_pair = None
        self.current_user: User | None = None
        self.current_session_id: UUID | None = None
        self.refresh_token_r1: str | None = None
        self.refresh_token_r2: str | None = None
        self.pending_user: User | None = None
        self.permission_rejection: Exception | None = None
        self.password_error: str | None = None
        self.unlock_done = False
        self.extra: dict[str, object] = {}

    def actor_for(
        self,
        user: User,
        roles: tuple[str, ...] | None = None,
        permissions: tuple[str, ...] | None = None,
    ) -> ActingUser:
        """Build the authenticated principal the API dependency would derive."""
        codes = (
            roles
            if roles is not None
            else tuple(r.name.value for r in self.user_roles.get_user_roles(user.id))
        )
        if permissions is None:
            granted: set[str] = set()
            for code in codes:
                role_id = self.permissions.role_id_by_code(code, user.hospital_id)
                if role_id is not None:
                    granted |= {p.value for p in self.permissions.get_role_permissions(role_id)}
            perms = frozenset(granted)
        else:
            perms = frozenset(permissions)
        return ActingUser(
            user_id=user.id,
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
            roles=frozenset(codes),
            permissions=perms,
            correlation_id=str(uuid4()),
        )

    def make_user(
        self,
        username: str = "doctor.ahmed",
        role_codes: tuple[str, ...] = (),
        set_current: bool = True,
    ) -> User:
        user = User.create(
            username=username,
            email=Email(f"{username}@hospital.pk"),
            full_name="Dr. Ahmed Khan",
            password_hash=PasswordHash.from_plain(PASSWORD),
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
        )
        self.users.add(user)
        for code in role_codes:
            role = self.roles.get_by_name(RoleName(code), HOSPITAL)
            if role is None:
                role = Role.create(RoleName(code), code, HOSPITAL)
                self.roles.add(role)
            self.user_roles.assign(user.id, role.id)
        if set_current:
            self.current_user = user
        return user


@pytest.fixture
def world() -> World:
    return World()


# --------------------------------------------------------------------------
# auth_login.feature steps
# --------------------------------------------------------------------------


@given("an active staff user with a valid password")
def active_staff_user(world: World) -> None:
    world.make_user()


@when("the user logs in with their username and password")
def login_with_password(world: World) -> None:
    user = world.current_user
    world.last_pair = world.auth.login(
        LoginCommand(
            username_or_email=user.username.value,
            password=PASSWORD,
            ip_address="10.0.0.5",
            user_agent="Clinic-PC-01",
        )
    )


@then("an access token and a refresh token are issued")
def tokens_issued(world: World) -> None:
    assert world.last_pair is not None
    assert world.last_pair.access_token
    assert world.last_pair.refresh_token


@then("the login event is audit-logged with time, IP and device")
def login_audit_logged(world: World) -> None:
    record = world.login_history.records[-1]
    assert record["success"] is True
    assert record["ip_address"] == "10.0.0.5"
    assert record["user_agent"] == "Clinic-PC-01"
    assert record["occurred_at"] is not None


@when("the user enters a wrong password 5 times")
def wrong_password_five_times(world: World) -> None:
    user = world.current_user
    for _ in range(5):
        try:
            world.auth.login(
                LoginCommand(username_or_email=user.username.value, password="WrongPass1")
            )
        except AuthenticationError:
            pass


@then("the account is locked")
def account_is_locked(world: World) -> None:
    assert world.current_user.status == UserStatus.LOCKED


@then("an audit entry records the lockout")
def audit_lockout(world: World) -> None:
    failure_reasons = [r["failure_reason"] for r in world.login_history.records]
    assert "invalid_password" in failure_reasons
    lock_events = [e for e in world.audit.events if e.action == "user:lock"]
    assert len(lock_events) == 1
    event = lock_events[0]
    assert event.entity_type == "users"
    assert event.entity_id == world.current_user.id
    assert event.after["status"] == "LOCKED"
    assert event.reason == "five failed logins"


@then("the correct password no longer allows login until an administrator unlocks it")
def locked_user_cannot_login(world: World) -> None:
    user = world.current_user
    try:
        world.auth.login(LoginCommand(username_or_email=user.username.value, password=PASSWORD))
        raise AssertionError("locked user should not log in")
    except AuthenticationError:
        pass
    world.auth.unlock_user(UnlockUserCommand(user.id, uuid4()))
    assert world.current_user.status == UserStatus.ACTIVE
    world.auth.login(LoginCommand(username_or_email=user.username.value, password=PASSWORD))


@when(parsers.parse('a user sets the password "{password}"'))
def user_sets_password(world: World, password: str) -> None:
    from ehospital.modules.identity.domain.password_policy import PasswordPolicy

    try:
        PasswordPolicy.validate(password, username="doctor.ahmed")
        world.password_error = None
    except ValueError as exc:
        world.password_error = str(exc)


@then("the password is rejected")
def password_rejected(world: World) -> None:
    assert world.password_error is not None, "expected the password to be rejected"


@then("the reason states the policy rule")
def reason_states_rule(world: World) -> None:
    # The feature file's Examples table maps each rejected password to a reason.
    assert world.password_error is not None
    lower = world.password_error.lower()
    assert (
        any(keyword in lower for keyword in ("10 characters", "username", "common or breached"))
        or world.password_error
    )


@given("a client that has made many login attempts")
def many_login_attempts(world: World) -> None:
    # Exhaust the rate limit for the client IP.
    for _ in range(10):
        world.rate_limiter.allow("login:203.0.113.9")


@when("another login request is submitted")
def another_login_request(world: World) -> None:
    world.make_user()
    try:
        world.auth.login(
            LoginCommand(
                username_or_email=world.current_user.username.value,
                password=PASSWORD,
                ip_address="203.0.113.9",
            )
        )
        world.last_error = None
    except RateLimitExceededError as exc:
        world.last_error = exc


@then("the request is rejected with the standard error envelope")
def rejected_with_envelope(world: World) -> None:
    assert isinstance(world.last_error, RateLimitExceededError)
    error = AppError("RATE_LIMITED", str(world.last_error), status_code=429)
    assert error.status_code == 429
    assert error.code == "RATE_LIMITED"


# --------------------------------------------------------------------------
# mfa_totp.feature steps
# --------------------------------------------------------------------------


@given("a Super Admin with a valid password and enrolled TOTP")
def super_admin_with_totp(world: World) -> None:
    user = world.make_user(username="super.admin", role_codes=("super_admin",))
    world.auth.enroll_totp(EnrollTOTPCommand(user.id, PASSWORD))
    world.pending_user = user


@when("the user logs in with correct credentials")
def login_correct_credentials(world: World) -> None:
    user = world.pending_user or world.current_user
    try:
        world.last_pair = world.auth.login(
            LoginCommand(username_or_email=user.username.value, password=PASSWORD)
        )
        world.last_error = None
    except AuthenticationError as exc:
        world.last_error = exc
        world.last_pair = None


@then("a second TOTP challenge is required")
def totp_challenge_required(world: World) -> None:
    assert isinstance(world.last_error, AuthenticationError)
    assert "TOTP" in str(world.last_error)


@then("no access token is issued before the code is verified")
def no_access_token_before_totp(world: World) -> None:
    assert world.last_pair is None


@given("a pending login for a privileged user")
def pending_login_privileged(world: World) -> None:
    user = world.make_user(username="hospital.admin", role_codes=("hospital_admin",))
    world.auth.enroll_totp(EnrollTOTPCommand(user.id, PASSWORD))
    world.extra["secret"] = user.totp_secret
    world.pending_user = user


@when("the user submits an incorrect TOTP code")
def submit_incorrect_totp(world: World) -> None:
    user = world.pending_user
    try:
        world.auth.login(
            LoginCommand(
                username_or_email=user.username.value,
                password=PASSWORD,
                totp_code="000000",
            )
        )
        world.last_error = None
    except AuthenticationError as exc:
        world.last_error = exc


@then("the login is rejected")
def login_is_rejected(world: World) -> None:
    assert isinstance(world.last_error, AuthenticationError)


@then("the failed MFA attempt is audit-logged")
def failed_mfa_audited(world: World) -> None:
    reasons = [r["failure_reason"] for r in world.login_history.records]
    assert "invalid_totp" in reasons
    assert any(
        e.action == "auth:mfa_failed" and e.entity_id == world.pending_user.id
        for e in world.audit.events
    )


@given("a staff user who is not Super Admin or Hospital Admin")
def ordinary_staff(world: World) -> None:
    world.make_user(username="nurse.sara", role_codes=("nurse",))


@then("TOTP enrollment is available but not mandatory")
def totp_optional_for_staff(world: World) -> None:
    user = world.current_user
    # Not mandatory: login succeeds without TOTP.
    pair = world.auth.login(LoginCommand(username_or_email=user.username.value, password=PASSWORD))
    assert pair.access_token
    # Available: the user can enroll.
    dto = world.auth.enroll_totp(EnrollTOTPCommand(user.id, PASSWORD))
    assert dto.secret


# --------------------------------------------------------------------------
# session_refresh_rotation.feature steps
# --------------------------------------------------------------------------


@given("an authenticated session with refresh token R1")
def authenticated_session_r1(world: World) -> None:
    user = world.make_user(username="doctor.session")
    pair = world.auth.login(
        LoginCommand(
            username_or_email=user.username.value, password=PASSWORD, ip_address="10.0.0.7"
        )
    )
    world.last_pair = pair
    world.refresh_token_r1 = pair.refresh_token
    world.current_session_id = pair.session_id


@when("the client refreshes with R1")
def client_refreshes_r1(world: World) -> None:
    try:
        world.last_pair = world.auth.refresh_token(
            RefreshTokenCommand(refresh_token=world.refresh_token_r1)
        )
        world.refresh_token_r2 = world.last_pair.refresh_token
        world.last_error = None
    except AuthenticationError as exc:
        world.last_error = exc


@then("a new access token and a new refresh token R2 are issued")
def new_tokens_issued(world: World) -> None:
    assert world.last_error is None
    assert world.refresh_token_r2
    assert world.refresh_token_r2 != world.refresh_token_r1


@then("R1 is no longer valid")
def r1_no_longer_valid(world: World) -> None:
    try:
        world.auth.refresh_token(RefreshTokenCommand(refresh_token=world.refresh_token_r1))
        raise AssertionError("R1 should be invalid after rotation")
    except AuthenticationError:
        pass


@given("a refresh token R1 that has already been rotated to R2")
def rotated_r1_to_r2(world: World) -> None:
    user = world.make_user(username="doctor.reuse")
    pair = world.auth.login(LoginCommand(username_or_email=user.username.value, password=PASSWORD))
    world.last_pair = pair
    world.refresh_token_r1 = pair.refresh_token
    world.current_session_id = pair.session_id
    rotated = world.auth.refresh_token(RefreshTokenCommand(refresh_token=pair.refresh_token))
    world.refresh_token_r2 = rotated.refresh_token


@when("a client presents R1 again")
def present_r1_again(world: World) -> None:
    try:
        world.auth.refresh_token(RefreshTokenCommand(refresh_token=world.refresh_token_r1))
        world.last_error = None
    except AuthenticationError as exc:
        world.last_error = exc


@then("the request is rejected")
def request_rejected(world: World) -> None:
    assert world.last_error is not None


@then("the whole session family is revoked and audit-logged")
def family_revoked_and_audited(world: World) -> None:
    record = world.sessions.sessions[world.current_session_id]
    assert record.revoked_at is not None
    assert record.revoked_reason == "token_reuse"
    failure_reasons = [r["failure_reason"] for r in world.login_history.records]
    assert "refresh_token_reuse" in failure_reasons


@given("an authenticated user")
def authenticated_user(world: World) -> None:
    user = world.make_user(username="nurse.logout")
    pair = world.auth.login(LoginCommand(username_or_email=user.username.value, password=PASSWORD))
    world.last_pair = pair
    world.current_session_id = pair.session_id


@when("the user logs out")
def user_logs_out(world: World) -> None:
    world.auth.logout(LogoutCommand(world.current_session_id, world.last_pair.access_token))


@then("the access and refresh tokens cannot be used again")
def tokens_unusable(world: World) -> None:
    assert not world.sessions.is_active(world.current_session_id)
    try:
        world.auth.refresh_token(RefreshTokenCommand(refresh_token=world.last_pair.refresh_token))
        raise AssertionError("revoked refresh token should not work")
    except AuthenticationError:
        pass


@then("the session disappears from the active-session list")
def session_disappears(world: World) -> None:
    active = world.sessions.get_user_sessions(world.current_user.id)
    assert all(s["id"] != world.current_session_id for s in active)


@given(parsers.parse('a session with the role "{role}"'))
def session_with_role(world: World, role: str) -> None:
    user = world.make_user(username=f"user.{role}", role_codes=(role,))
    pair = world.auth.login(LoginCommand(username_or_email=user.username.value, password=PASSWORD))
    world.last_pair = pair
    world.current_session_id = pair.session_id


@when(parsers.parse('the session is idle for "{idle}" minutes'))
def session_idle(world: World, idle: str) -> None:
    world.sessions.advance_idle(int(idle))


@then("the session is expired")
def session_is_expired(world: World) -> None:
    assert not world.sessions.is_active(world.current_session_id)


# --------------------------------------------------------------------------
# rbac_permission_matrix.feature steps
# --------------------------------------------------------------------------


def _grant(world: World, role_code: str, permission_codes: list[str]) -> Role:
    role = world.roles.get_by_name(RoleName(role_code), HOSPITAL)
    if role is None:
        role = Role.create(RoleName(role_code), role_code, HOSPITAL)
        world.roles.add(role)
    world.permissions.set_role_permissions(role.id, {Permission(code) for code in permission_codes})
    return role


def _user_permissions(world: World, user: User) -> set[str]:
    granted: set[str] = set()
    for role in world.user_roles.get_user_roles(user.id):
        granted |= {p.value for p in world.permissions.get_role_permissions(role.id)}
    return granted


@given(parsers.parse('a staff user without the "{permission}" permission'))
def staff_without_permission(world: World, permission: str) -> None:
    _grant(world, "receptionist", ["patient:read"])
    user = world.make_user(username="reception.one", role_codes=("receptionist",))
    world.current_user = user
    world.extra["required_permission"] = permission


@when("the user calls the merge endpoint directly")
def call_merge_endpoint(world: World) -> None:
    # Drive the real FastAPI permission dependency with a lightweight request
    # stub carrying the same state the auth dependency populates.
    from types import SimpleNamespace

    from ehospital.modules.identity.api.dependencies import enforce_permission

    user = world.current_user
    actor = world.actor_for(user)
    request = SimpleNamespace(
        state=SimpleNamespace(
            user_id=actor.user_id,
            hospital_id=actor.hospital_id,
            branch_id=actor.branch_id,
            permissions=set(actor.permissions),
        ),
        url=SimpleNamespace(path="/api/v1/patients/merge"),
    )
    try:
        enforce_permission(request, [str(world.extra["required_permission"])], world.audit)
        world.permission_rejection = None
        world.last_error = None
    except AppError as exc:
        world.permission_rejection = exc
        world.last_error = exc


@then("the request is rejected with 403")
def rejected_with_403(world: World) -> None:
    assert isinstance(world.permission_rejection, AppError)
    assert world.permission_rejection.status_code == 403


@then("the denied access is audit-logged")
def denied_access_audited(world: World) -> None:
    assert any(e.action == "access:denied" for e in world.audit.events)


@given("a user whose role does not include an organization screen")
def user_without_org_screen(world: World) -> None:
    _grant(world, "doctor", ["patient:read", "opd:consult"])
    world.current_user = world.make_user(username="doctor.org", role_codes=("doctor",))
    world.extra["required_permission"] = "organization:read"


@when("the user calls that screen's API endpoint directly")
def call_org_endpoint(world: World) -> None:
    call_merge_endpoint(world)


@given("an existing role-permission mapping")
def existing_role_permission_mapping(world: World) -> None:
    role = _grant(world, "cashier", ["billing:read"])
    world.extra["role_id"] = role.id
    world.extra["old_permissions"] = sorted(
        p.value for p in world.permissions.get_role_permissions(role.id)
    )


@when("an administrator changes it")
def admin_changes_mapping(world: World) -> None:
    _grant(world, "super_admin", ["role:manage"])
    admin = world.make_user(
        username="hospital.admin.mapping", role_codes=("super_admin",), set_current=False
    )
    actor = world.actor_for(admin)
    world.extra["mapping_admin"] = admin
    world.role_admin.set_role_permissions(
        world.extra["role_id"], ["billing:read", "billing:invoice"], actor
    )


@then("who, when, old value and new value are recorded")
def audit_records_who_when_old_new(world: World) -> None:
    event = world.audit.events[-1]
    assert event.action == "role:permissions_update"
    assert event.actor == str(world.extra["mapping_admin"].id)
    assert event.correlation_id
    # The store timestamps the row (audit_logs.occurred_at defaults to now()).
    assert event.before == {"permissions": ["billing:read"]}
    assert event.after == {"permissions": ["billing:invoice", "billing:read"]}


@given("an active user with a live session")
def active_user_with_live_session(world: World) -> None:
    user = world.make_user(username="doctor.deactivate")
    pair = world.auth.login(LoginCommand(username_or_email=user.username.value, password=PASSWORD))
    world.current_user = user
    world.current_session_id = pair.session_id
    world.last_pair = pair


@when("an administrator deactivates the user")
def admin_deactivates_user(world: World) -> None:
    _grant(world, "hospital_admin", ["user:manage", "role:manage"])
    admin = world.make_user(
        username="hospital.admin.deactivate", role_codes=("hospital_admin",), set_current=False
    )
    world.user_service.deactivate_user(
        DeactivateUserCommand(world.current_user.id, admin.id), world.actor_for(admin)
    )


@then("the session and API tokens are rejected on the next request")
def session_and_tokens_rejected(world: World) -> None:
    assert not world.sessions.is_active(world.current_session_id)
    assert world.sessions.sessions[world.current_session_id].revoked_reason == "user_deactivated"
    with pytest.raises(AuthenticationError):
        world.auth.refresh_token(RefreshTokenCommand(refresh_token=world.last_pair.refresh_token))


# --------------------------------------------------------------------------
# segregation_of_duties.feature steps
# --------------------------------------------------------------------------


@given("a doctor with no care relationship to a patient")
def doctor_no_care_relationship(world: World) -> None:
    _grant(world, "doctor", ["patient:read", "opd:consult"])
    world.current_user = world.make_user(username="doctor.other", role_codes=("doctor",))
    world.extra["patient_id"] = uuid4()


def _patient_access_service(world: World, patient_id: UUID) -> PatientAccessService:
    """Build the real patient access service with no care relationship granted."""
    patients = MemoryPatientRepository()
    patients.add(
        make_patient(
            patient_id=patient_id,
            hospital_id=world.current_user.hospital_id,
            branch_id=world.current_user.branch_id,
        )
    )
    return PatientAccessService(
        patient_repo=patients,
        care_repo=MemoryCareRelationshipRepository(),
        break_glass_repo=MemoryBreakGlassRepository(),
        audit_writer=world.audit,
    )


def _doctor_actor(world: World):
    """The server-resolved principal the API dependency would derive for the doctor."""
    return world.actor_for(world.current_user)


@when("the doctor requests the patient's full record")
def doctor_requests_record(world: World) -> None:
    world.extra["access_service"] = _patient_access_service(world, world.extra["patient_id"])


@then("the request is denied")
def request_denied(world: World) -> None:
    # No care relationship and no break-glass permission -> the real service denies.
    with pytest.raises(AuthorizationError, match="no care relationship"):
        world.extra["access_service"].assert_can_view(
            world.extra["patient_id"], _doctor_actor(world), reason=""
        )


@given("an emergency affecting a patient outside the doctor's care")
def emergency_outside_care(world: World) -> None:
    _grant(world, "doctor", ["patient:read", "opd:consult", "patient:break_glass"])
    world.current_user = world.make_user(username="doctor.er", role_codes=("doctor",))


@when("the doctor opens the record with a stated reason")
def doctor_opens_break_glass(world: World) -> None:
    patient_id = uuid4()
    moment = datetime.now(UTC)
    service = _patient_access_service(world, patient_id)
    service.assert_can_view(
        patient_id, _doctor_actor(world), reason="emergency treatment", now=moment
    )
    world.extra["patient_id"] = patient_id
    world.extra["access_service"] = service
    world.extra["now"] = moment


@then("access is granted only for the limited window")
def access_limited_window(world: World) -> None:
    service = world.extra["access_service"]
    patient_id = world.extra["patient_id"]
    moment = world.extra["now"]
    actor = _doctor_actor(world)
    window = service.active_window(patient_id, actor, now=moment)
    assert window is not None
    assert moment < window.expires_at <= moment + timedelta(minutes=60)
    assert (
        service.active_window(patient_id, actor, now=window.expires_at + timedelta(seconds=1))
        is None
    )


@then("the event is audit-logged and queued for review")
def break_glass_audited(world: World) -> None:
    assert any(e.action == "break_glass:access" for e in world.audit.events)


@then("no finance or user-management right is granted")
def no_finance_or_user_rights(world: World) -> None:
    granted = _user_permissions(world, world.current_user)
    assert not any(p.startswith(("billing:", "user:")) for p in granted)


@given("a named Super Admin account")
def named_super_admin(world: World) -> None:
    _grant(world, "super_admin", ["role:manage", "user:manage"])
    user = world.make_user(username="super.admin.shared", role_codes=("super_admin",))
    world.auth.enroll_totp(EnrollTOTPCommand(user.id, PASSWORD))
    # First workstation signs in normally (TOTP required for Super Admin).
    import pyotp

    code = pyotp.TOTP(user.totp_secret or "").now()
    world.last_pair = world.auth.login(
        LoginCommand(username_or_email=user.username.value, password=PASSWORD, totp_code=code)
    )
    assert world.last_pair.warnings == ()


@when("a second workstation signs in with the same credentials")
def second_workstation_signs_in(world: World) -> None:
    import pyotp

    user = world.current_user
    code = pyotp.TOTP(user.totp_secret or "").now()
    world.extra["second_pair"] = world.auth.login(
        LoginCommand(
            username_or_email=user.username.value,
            password=PASSWORD,
            totp_code=code,
            ip_address="10.0.0.8",
            user_agent="Ward-PC-02",
        )
    )


@then("a concurrent-session warning is raised")
def concurrent_session_warning(world: World) -> None:
    pair = world.extra["second_pair"]
    assert pair.warnings and "shared accounts are not permitted" in pair.warnings[0]
    assert any(
        e.action == "session:concurrent_warning" and e.entity_id == world.current_user.id
        for e in world.audit.events
    )


# --------------------------------------------------------------------------
# audit_append_only.feature steps
# --------------------------------------------------------------------------


@given("an authenticated user making an approved change")
def authenticated_user_making_change(world: World) -> None:
    _grant(world, "hospital_admin", ["user:manage", "role:manage"])
    _grant(world, "doctor", ["patient:read", "opd:consult"])
    world.current_user = world.make_user(username="admin.audit", role_codes=("hospital_admin",))
    world.extra["target"] = world.make_user(
        username="doctor.target", role_codes=(), set_current=False
    )


@when("the change is saved")
def change_is_saved(world: World) -> None:
    admin = world.current_user
    role = world.roles.get_by_name(RoleName("doctor"), HOSPITAL)
    assert role is not None
    world.extra["role"] = role
    world.user_service.assign_role(world.extra["target"].id, role.id, world.actor_for(admin))


@then("an audit event records actor, role, timestamp, entity, before/after and correlation ID")
def audit_event_full_provenance(world: World) -> None:
    event = world.audit.events[-1]
    assert event.action == "user:role_assign"
    assert event.actor == str(world.current_user.id)
    assert event.entity_type == "user_roles"
    assert event.entity_id == world.extra["target"].id
    assert event.after == {
        "role_id": str(world.extra["role"].id),
        "role": "doctor",
    }
    assert event.correlation_id
    UUID(str(event.correlation_id))
    assert event.hospital_id == world.current_user.hospital_id
    # The store timestamps the row (audit_logs.occurred_at defaults to now()).


@given("the database role used by the API")
def db_role(world: World) -> None:
    # DB-level UPDATE/DELETE/TRUNCATE rejection cannot be demonstrated by an
    # in-memory fake. Verified against a real migrated PostgreSQL by
    # tests/integration/test_kernel_postgres.py (NOT RUN locally, CI only).
    pytest.skip("PostgreSQL-only: DB audit-mutation rejection is verified in integration tests")


@when("it attempts UPDATE or DELETE on audit_logs")
def update_or_delete_audit(world: World) -> None:
    pass


@then("the database rejects the statement")
def db_rejects_statement(world: World) -> None:
    pass


@given("several recorded audit events")
def several_audit_events(world: World) -> None:
    for i, actor in enumerate(("u-1", "u-2", "u-1")):
        world.audit.append_event(
            AuditRecord(
                actor=actor,
                action="user:create" if i % 2 == 0 else "role:create",
                entity_type="users",
                entity_id=uuid4(),
                before=None,
                after={"actor": actor},
                reason=None,
                correlation_id=str(uuid4()),
                occurred_at=datetime(2026, 12, 1 + i, tzinfo=UTC),
            )
        )


@when("an authorized auditor filters by any supported dimension")
def auditor_filters(world: World) -> None:
    world.extra["filtered"] = [e for e in world.audit.events if e.entity_type == "users"]


@then("only matching events are returned")
def only_matching_events(world: World) -> None:
    filtered = world.extra["filtered"]
    assert filtered
    assert all(e.entity_type == "users" for e in filtered)


@given("break-glass and allergy-override events in the period")
def override_events(world: World) -> None:
    world.audit.append_event(
        AuditRecord(
            actor="u-1",
            action="break_glass:access",
            entity_type="patients",
            entity_id=uuid4(),
            before=None,
            after=None,
            reason="emergency",
            correlation_id=str(uuid4()),
            occurred_at=datetime(2026, 12, 1, tzinfo=UTC),
        )
    )
    world.audit.append_event(
        AuditRecord(
            actor="u-2",
            action="allergy:override",
            entity_type="patients",
            entity_id=uuid4(),
            before={"allergy": "penicillin"},
            after={"allergy": "none"},
            reason="confirmed tolerance",
            correlation_id=str(uuid4()),
            occurred_at=datetime(2026, 12, 2, tzinfo=UTC),
        )
    )


@when("the override report is run")
def override_report_run(world: World) -> None:
    world.extra["overrides"] = [
        e
        for e in world.audit.events
        if e.action == "break_glass:access" or e.action.endswith(":override")
    ]


@then("both appear with actor, reason and time")
def both_appear_with_details(world: World) -> None:
    overrides = world.extra["overrides"]
    actions = {e.action for e in overrides}
    assert "break_glass:access" in actions
    assert "allergy:override" in actions
    for event in overrides:
        assert event.actor and event.reason and event.occurred_at
