"""HTTP-level tests for the Identity API.

The FastAPI dependencies are overridden with in-memory repositories so the full
routing stack (auth dependency, permission dependency, services, error
envelope) is exercised without PostgreSQL. PostgreSQL-specific guarantees
(rollback on failure, audit trigger, migrations) are covered in
``tests/integration``.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pyotp
import pytest
from fastapi.testclient import TestClient

from ehospital.main import create_app
from ehospital.modules.identity.api.dependencies import (
    get_audit_writer,
    get_auth_service,
    get_db,
    get_department_repo,
    get_login_history_repo,
    get_permission_repo,
    get_role_repo,
    get_session_repo,
    get_user_repo,
    get_user_role_repo,
)
from ehospital.modules.identity.application.commands import EnrollTOTPCommand
from ehospital.modules.identity.application.services.auth_service import AuthService
from ehospital.modules.identity.domain.department import Department
from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.user import User, UserStatus
from ehospital.modules.identity.domain.value_objects import (
    Email,
    PasswordHash,
    Permission,
    RoleName,
    Username,
)
from ehospital.shared.rate_limit import InMemoryRateLimiter

HOSPITAL = UUID("11111111-1111-1111-1111-111111111111")
OTHER_HOSPITAL = UUID("22222222-2222-2222-2222-222222222222")
BRANCH = UUID("33333333-3333-3333-3333-333333333333")
PASSWORD = "SecurePass123"
CATALOGUE = {
    Permission(code)
    for code in (
        "patient:read",
        "patient:merge",
        "user:manage",
        "role:manage",
        "organization:read",
        "billing:read",
        "billing:invoice",
    )
}


class FakeSession:
    """Stands in for SQLAlchemy Session: tracks commits for assertions."""

    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        return None


class MemoryUserRepo:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}

    def add(self, user: User) -> None:
        self.users[user.id] = user

    def get(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    def get_by_username(self, username: Username, hospital_id: UUID | None = None) -> User | None:
        return next(
            (
                u
                for u in self.users.values()
                if u.username == username and (hospital_id is None or u.hospital_id == hospital_id)
            ),
            None,
        )

    def get_by_email(self, email: Email, hospital_id: UUID | None = None) -> User | None:
        return next(
            (
                u
                for u in self.users.values()
                if u.email == email and (hospital_id is None or u.hospital_id == hospital_id)
            ),
            None,
        )

    def list_by_hospital(
        self,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: Any = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[User]:
        rows = [u for u in self.users.values() if u.hospital_id == hospital_id]
        if branch_id is not None:
            rows = [u for u in rows if u.branch_id == branch_id]
        return rows[offset : offset + limit]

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


class MemoryPermissionRepo:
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


class MemorySessionRepo:
    IDLE_LIMIT_MINUTES = 30

    def __init__(self) -> None:
        self.sessions: dict[UUID, dict[str, Any]] = {}
        self.now: datetime = datetime.now(UTC)

    def create_session(
        self,
        session_id: UUID,
        user_id: UUID,
        refresh_token_hash: str,
        user_agent: str | None,
        ip_address: str | None,
        expires_at: int,
    ) -> UUID:
        self.sessions[session_id] = {
            "id": session_id,
            "user_id": str(user_id),
            "refresh_hash": refresh_token_hash,
            "user_agent": user_agent,
            "ip_address": ip_address,
            "created_at": self.now,
            "last_used_at": self.now,
            "expires_at": datetime.fromtimestamp(expires_at, tz=UTC),
            "revoked": False,
            "revoked_reason": None,
        }
        return session_id

    def _active(self, s: dict[str, Any], idle: int) -> bool:
        if s["revoked"]:
            return False
        if self.now >= s["expires_at"]:
            return False
        return self.now - s["last_used_at"] <= timedelta(minutes=idle)

    def get_session(self, session_id: UUID) -> dict[str, Any] | None:
        s = self.sessions.get(session_id)
        if s is None or not self._active(s, self.IDLE_LIMIT_MINUTES):
            return None
        return dict(s)

    def touch_session(self, session_id: UUID) -> None:
        s = self.sessions.get(session_id)
        if s and not s["revoked"]:
            s["last_used_at"] = self.now

    def get_user_sessions(
        self, user_id: UUID, idle_timeout_minutes: int = IDLE_LIMIT_MINUTES
    ) -> list[dict[str, Any]]:
        return [
            dict(s)
            for s in self.sessions.values()
            if s["user_id"] == str(user_id) and self._active(s, idle_timeout_minutes)
        ]

    def revoke_session(self, session_id: UUID, reason: str = "logout") -> bool:
        s = self.sessions.get(session_id)
        if s and not s["revoked"]:
            s["revoked"] = True
            s["revoked_reason"] = reason
            return True
        return False

    def revoke_user_sessions(self, user_id: UUID, reason: str = "user_deactivated") -> int:
        count = 0
        for s in self.sessions.values():
            if s["user_id"] == str(user_id) and not s["revoked"]:
                s["revoked"] = True
                s["revoked_reason"] = reason
                count += 1
        return count

    def rotate_refresh_token(
        self,
        session_id: UUID,
        old_refresh_token_hash: str,
        new_refresh_token_hash: str,
        new_expires_at: int,
        idle_timeout_minutes: int = IDLE_LIMIT_MINUTES,
    ) -> str:
        s = self.sessions.get(session_id)
        if s is None or not self._active(s, idle_timeout_minutes):
            return "invalid"
        if s["refresh_hash"] != old_refresh_token_hash:
            s["revoked"] = True
            s["revoked_reason"] = "token_reuse"
            return "reused"
        s["refresh_hash"] = new_refresh_token_hash
        s["last_used_at"] = self.now
        s["expires_at"] = datetime.fromtimestamp(new_expires_at, tz=UTC)
        return "rotated"

    def validate_refresh_token(
        self,
        session_id: UUID,
        refresh_token_hash: str,
        idle_timeout_minutes: int = IDLE_LIMIT_MINUTES,
    ) -> bool:
        s = self.sessions.get(session_id)
        if s is None or not self._active(s, idle_timeout_minutes):
            return False
        return bool(s["refresh_hash"] == refresh_token_hash)


class MemoryLoginHistoryRepo:
    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    def record_login(
        self,
        user_id: UUID | None,
        success: bool,
        ip_address: str | None,
        user_agent: str | None,
        mfa_used: bool,
        failure_reason: str | None = None,
    ) -> None:
        self.records.append(
            {
                "id": len(self.records) + 1,
                "user_id": user_id,
                "success": success,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "mfa_used": mfa_used,
                "failure_reason": failure_reason,
                "occurred_at": datetime.now(UTC),
            }
        )

    def get_user_history(
        self, user_id: UUID, limit: int = 50, offset: int = 0
    ) -> list[dict[str, Any]]:
        rows = [r for r in self.records if r["user_id"] == user_id]
        return rows[offset : offset + limit]


class MemoryDepartmentRepo:
    def __init__(self) -> None:
        self.departments: dict[UUID, Department] = {}
        self.assignments: list[tuple[UUID, UUID, UUID]] = []

    def add(self, department: Department) -> None:
        self.departments[department.id] = department

    def get(self, department_id: UUID) -> Department | None:
        return self.departments.get(department_id)

    def list_by_hospital(self, hospital_id: UUID) -> list[Department]:
        return [d for d in self.departments.values() if d.hospital_id == hospital_id]

    def assign_user_department(
        self, hospital_id: UUID, user_id: UUID, department_id: UUID, assigned_by: UUID | None
    ) -> None:
        self.assignments.append((user_id, department_id, hospital_id))

    def list_user_departments(self, hospital_id: UUID, user_id: UUID) -> list[str]:
        return [
            self.departments[d].name
            for uid, d, hid in self.assignments
            if uid == user_id and hid == hospital_id and d in self.departments
        ]


class MemoryAuditWriter:
    def __init__(self) -> None:
        self.events: list[Any] = []

    def append(self, event: Any) -> None:
        self.events.append(event)


class ApiWorld:
    """Wires the API with in-memory repositories and provides seeding helpers."""

    def __init__(self) -> None:
        self.app = create_app()
        self.session = FakeSession()
        self.users = MemoryUserRepo()
        self.roles = MemoryRoleRepo()
        self.user_roles = MemoryUserRoleRepo(self.roles)
        self.permissions = MemoryPermissionRepo(self.roles)
        self.sessions = MemorySessionRepo()
        self.history = MemoryLoginHistoryRepo()
        self.departments = MemoryDepartmentRepo()
        self.audit = MemoryAuditWriter()
        self.rate_limiter = InMemoryRateLimiter(limit=100, window_seconds=60)
        self.auth = AuthService(
            user_repo=self.users,
            session_repo=self.sessions,
            login_history_repo=self.history,
            user_role_repo=self.user_roles,
            rate_limiter=self.rate_limiter,
            audit_writer=self.audit,
        )
        self._override_dependencies()
        self.client = TestClient(self.app)

    def _override_dependencies(self) -> None:
        def _db() -> Iterator[FakeSession]:
            yield self.session

        self.app.dependency_overrides[get_db] = _db
        self.app.dependency_overrides[get_auth_service] = lambda: self.auth
        self.app.dependency_overrides[get_audit_writer] = lambda: self.audit
        self.app.dependency_overrides[get_user_repo] = lambda: self.users
        self.app.dependency_overrides[get_role_repo] = lambda: self.roles
        self.app.dependency_overrides[get_permission_repo] = lambda: self.permissions
        self.app.dependency_overrides[get_user_role_repo] = lambda: self.user_roles
        self.app.dependency_overrides[get_session_repo] = lambda: self.sessions
        self.app.dependency_overrides[get_login_history_repo] = lambda: self.history
        self.app.dependency_overrides[get_department_repo] = lambda: self.departments

    def seed_role(
        self, code: str, permission_codes: list[str], hospital_id: UUID = HOSPITAL
    ) -> Role:
        role = self.roles.get_by_name(RoleName(code), hospital_id)
        if role is None:
            role = Role.create(RoleName(code), code, hospital_id)
            self.roles.add(role)
        self.permissions.set_role_permissions(role.id, {Permission(c) for c in permission_codes})
        return role

    def seed_user(
        self,
        username: str,
        role_codes: tuple[str, ...] = (),
        hospital_id: UUID = HOSPITAL,
        status: UserStatus = UserStatus.ACTIVE,
    ) -> User:
        user = User.create(
            username=username,
            email=Email(f"{username}@hospital.pk"),
            full_name="Dr. Test User",
            password_hash=PasswordHash.from_plain(PASSWORD),
            hospital_id=hospital_id,
            branch_id=BRANCH,
            must_change_password=False,
        )
        user.status = status
        self.users.add(user)
        for code in role_codes:
            role = self.roles.get_by_name(RoleName(code), hospital_id)
            if role is None:
                role = Role.create(RoleName(code), code, hospital_id)
                self.roles.add(role)
            self.user_roles.assign(user.id, role.id)
        return user

    def login(
        self,
        username: str,
        password: str = PASSWORD,
        totp_code: str | None = None,
        hospital_id: UUID | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"username_or_email": username, "password": password}
        if totp_code is not None:
            payload["totp_code"] = totp_code
        if hospital_id is not None:
            payload["hospital_id"] = str(hospital_id)
        response = self.client.post("/api/v1/auth/login", json=payload)
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        return body

    def bearer(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def world() -> ApiWorld:
    return ApiWorld()


# ---------------------------------------------------------------------------
# Error envelope and authentication
# ---------------------------------------------------------------------------


def test_validation_error_uses_standard_envelope_without_echoing_input(world: ApiWorld) -> None:
    response = world.client.post("/api/v1/auth/login", json={"username_or_email": "doctor.x"})
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"code", "message", "correlation_id"}
    assert body["code"] == "VALIDATION_ERROR"
    assert "doctor.x" not in response.text
    assert "password" not in body["message"]


def test_unknown_route_uses_standard_envelope(world: ApiWorld) -> None:
    response = world.client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "NOT_FOUND"
    assert set(body) == {"code", "message", "correlation_id"}


def test_login_returns_tokens_and_me_lists_roles(world: ApiWorld) -> None:
    world.seed_role("doctor", ["patient:read"])
    world.seed_user("doctor.ahmed", ("doctor",))
    pair = world.login("doctor.ahmed")
    assert pair["access_token"] and pair["refresh_token"]
    assert pair["token_type"] == "Bearer"
    assert pair["must_change_password"] is False
    me = world.client.get("/api/v1/auth/me", headers=world.bearer(pair["access_token"]))
    assert me.status_code == 200
    assert me.json()["username"] == "doctor.ahmed"
    assert me.json()["roles"] == ["doctor"]
    # The shell builds role-filtered navigation from server-resolved permissions;
    # client-side role→permission guesswork is forbidden (Stack §5).
    assert me.json()["permissions"] == ["patient:read"]
    department = Department.create(
        hospital_id=HOSPITAL, branch_id=BRANCH, name="Medicine", code="MED"
    )
    world.departments.add(department)
    world.departments.assign_user_department(
        HOSPITAL, world.users.get_by_username(Username("doctor.ahmed")).id, department.id, None
    )  # type: ignore[union-attr]
    me = world.client.get("/api/v1/auth/me", headers=world.bearer(pair["access_token"]))
    assert me.json()["departments"] == ["Medicine"]
    assert any(e.action == "auth:login" for e in world.audit.events)


def test_locked_account_gives_the_same_generic_message_as_unknown_user(world: ApiWorld) -> None:
    world.seed_user("doctor.lock")
    unknown = world.client.post(
        "/api/v1/auth/login", json={"username_or_email": "ghost.user", "password": PASSWORD}
    )
    for _ in range(5):
        world.client.post(
            "/api/v1/auth/login",
            json={"username_or_email": "doctor.lock", "password": "WrongPass1"},
        )
    locked = world.client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "doctor.lock", "password": PASSWORD},
    )
    assert unknown.status_code == locked.status_code == 401
    assert unknown.json()["message"] == locked.json()["message"] == "Invalid credentials"
    assert world.session.commits >= 1  # failed attempts persisted before responding
    assert any(e.action == "user:lock" for e in world.audit.events)


# ---------------------------------------------------------------------------
# Authorization, tenancy and password-change enforcement (C2, H2, H4, M1)
# ---------------------------------------------------------------------------


def test_missing_permission_returns_403_envelope_and_is_audited(world: ApiWorld) -> None:
    world.seed_role("doctor", ["patient:read"])
    world.seed_user("doctor.plain", ("doctor",))
    pair = world.login("doctor.plain")
    resp = world.client.post(
        "/api/v1/users",
        headers=world.bearer(pair["access_token"]),
        json={
            "username": "nurse.new",
            "email": "nurse.new@hospital.pk",
            "full_name": "Nurse New",
            "password": "StrongPass123",
            "branch_id": str(BRANCH),
            "roles": [],
        },
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"
    denied = [e for e in world.audit.events if e.action == "access:denied"]
    assert len(denied) == 1
    assert denied[0].after["missing"] == ["user:manage"]


def test_admin_creates_user_in_own_hospital_only(world: ApiWorld) -> None:
    world.seed_role("user_admin", ["user:manage", "role:manage"])
    world.seed_role("doctor", ["patient:read"])
    world.seed_user("hospital.admin", ("user_admin",))
    pair = world.login("hospital.admin")
    resp = world.client.post(
        "/api/v1/users",
        headers=world.bearer(pair["access_token"]),
        json={
            "username": "doctor.new",
            "email": "doctor.new@hospital.pk",
            "full_name": "Dr New",
            "password": "StrongPass123",
            "branch_id": str(BRANCH),
            # Attempted cross-tenant payload is ignored; tenant comes from the token.
            "hospital_id": str(OTHER_HOSPITAL),
            "roles": ["doctor"],
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["hospital_id"] == str(HOSPITAL)
    assert body["must_change_password"] is True
    created = world.users.get(UUID(body["id"]))
    assert created is not None and created.hospital_id == HOSPITAL


def test_cross_tenant_user_access_is_not_found(world: ApiWorld) -> None:
    world.seed_role("user_admin", ["user:manage", "role:manage"])
    world.seed_user("hospital.admin", ("user_admin",))
    foreign = world.seed_user("doctor.foreign", hospital_id=OTHER_HOSPITAL)
    pair = world.login("hospital.admin")
    headers = world.bearer(pair["access_token"])
    assert world.client.get(f"/api/v1/users/{foreign.id}", headers=headers).status_code == 404
    resp = world.client.post(f"/api/v1/users/{foreign.id}/deactivate", headers=headers)
    assert resp.status_code == 404


def test_hospital_admin_cannot_grant_super_admin_or_edit_system_role(world: ApiWorld) -> None:
    world.seed_role("user_admin", ["user:manage", "role:manage"])
    world.seed_role("doctor", ["patient:read"])
    system_role = world.seed_role("super_admin", ["user:manage", "role:manage"])
    system_role.is_system_role = True
    world.seed_user("hospital.admin", ("user_admin",))
    pair = world.login("hospital.admin")
    headers = world.bearer(pair["access_token"])
    create = world.client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "username": "doctor.escalate",
            "email": "doctor.escalate@hospital.pk",
            "full_name": "Escalate",
            "password": "StrongPass123",
            "branch_id": str(BRANCH),
            "roles": ["super_admin"],
        },
    )
    assert create.status_code == 403
    update = world.client.put(
        f"/api/v1/roles/{system_role.id}/permissions",
        headers=headers,
        json={"permissions": ["patient:read"]},
    )
    assert update.status_code == 403


def test_unknown_permission_code_is_rejected(world: ApiWorld) -> None:
    world.seed_role("user_admin", ["user:manage", "role:manage"])
    role = world.seed_role("custom_role", [])
    world.seed_user("hospital.admin", ("user_admin",))
    pair = world.login("hospital.admin")
    resp = world.client.put(
        f"/api/v1/roles/{role.id}/permissions",
        headers=world.bearer(pair["access_token"]),
        json={"permissions": ["patient:read", "ghost:read"]},
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_PERMISSION"
    assert world.permissions.get_role_permissions(role.id) == set()


def test_must_change_password_blocks_protected_endpoints_until_changed(world: ApiWorld) -> None:
    world.seed_role("doctor", ["patient:read"])
    user = world.seed_user("doctor.mustchange", ("doctor",))
    user.must_change_password = True
    pair = world.login("doctor.mustchange")
    assert pair["must_change_password"] is True
    headers = world.bearer(pair["access_token"])
    blocked = world.client.get("/api/v1/users", headers=headers)
    assert blocked.status_code == 403
    # Also blocked on a different permission check: change password first.
    weak = world.client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": PASSWORD, "new_password": "password123"},
    )
    assert weak.status_code == 400
    assert weak.json()["code"] == "WEAK_PASSWORD"
    ok = world.client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": PASSWORD, "new_password": "AnotherStrongPass1"},
    )
    assert ok.status_code == 200
    assert user.must_change_password is False
    assert any(e.action == "user:change_password" for e in world.audit.events)


# ---------------------------------------------------------------------------
# TOTP (H3)
# ---------------------------------------------------------------------------


def test_privileged_user_without_totp_can_enroll_via_pre_auth_endpoint(world: ApiWorld) -> None:
    world.seed_role("super_admin", ["user:manage", "role:manage"])
    world.seed_user("super.admin", ("super_admin",))
    blocked = world.client.post(
        "/api/v1/auth/login", json={"username_or_email": "super.admin", "password": PASSWORD}
    )
    assert blocked.status_code == 401
    assert "TOTP enrollment is required" in blocked.json()["message"]

    begin = world.client.post(
        "/api/v1/auth/totp/enroll/begin",
        json={"username_or_email": "super.admin", "password": PASSWORD},
    )
    assert begin.status_code == 200, begin.text
    body = begin.json()
    assert set(body) == {"secret", "qr_code_uri"}
    code = pyotp.TOTP(body["secret"]).now()
    pair = world.login("super.admin", totp_code=code)
    assert pair["must_change_password"] is False or pair["must_change_password"] is True
    headers = world.bearer(pair["access_token"])
    # Enroll/disable step-up: password required; disable forbidden for privileged roles.
    disable = world.client.post(
        "/api/v1/auth/totp/disable",
        headers=headers,
        json={"password": PASSWORD, "totp_code": pyotp.TOTP(body["secret"]).now()},
    )
    assert disable.status_code == 400
    assert "mandatory" in disable.json()["message"]


def test_staff_can_enroll_and_disable_totp_with_step_up(world: ApiWorld) -> None:
    world.seed_role("doctor", ["patient:read"])
    world.seed_user("doctor.totp", ("doctor",))
    pair = world.login("doctor.totp")
    headers = world.bearer(pair["access_token"])
    enroll = world.client.post(
        "/api/v1/auth/totp/enroll", headers=headers, json={"password": PASSWORD}
    )
    assert enroll.status_code == 200
    secret = enroll.json()["secret"]
    disabled = world.client.post(
        "/api/v1/auth/totp/disable",
        headers=headers,
        json={"password": PASSWORD, "totp_code": pyotp.TOTP(secret).now()},
    )
    assert disabled.status_code == 200
    assert any(e.action == "auth:totp_enrolled" for e in world.audit.events)
    assert any(e.action == "auth:totp_disabled" for e in world.audit.events)


# ---------------------------------------------------------------------------
# Sessions and refresh rotation (H5, H8)
# ---------------------------------------------------------------------------


def test_refresh_rotates_and_reuse_revokes_the_session(world: ApiWorld) -> None:
    world.seed_user("doctor.session")
    pair = world.login("doctor.session")
    rotated = world.client.post(
        "/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]}
    )
    assert rotated.status_code == 200
    new_pair = rotated.json()
    assert new_pair["refresh_token"] != pair["refresh_token"]
    reuse = world.client.post("/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]})
    assert reuse.status_code == 401
    assert world.session.commits >= 1  # revocation persisted before raising
    assert any(e.action == "session:token_reuse" for e in world.audit.events)
    session_record = world.sessions.sessions[UUID(pair["session_id"])]
    assert session_record["revoked"] is True
    after = world.client.get("/api/v1/auth/me", headers=world.bearer(new_pair["access_token"]))
    assert after.status_code == 401


def test_session_list_logout_and_revoke_all(world: ApiWorld) -> None:
    world.seed_user("doctor.sessions")
    first = world.login("doctor.sessions")
    second = world.login("doctor.sessions")
    headers = world.bearer(first["access_token"])
    listed = world.client.get("/api/v1/auth/sessions", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 2
    assert world.client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert world.client.get("/api/v1/auth/me", headers=headers).status_code == 401
    headers2 = world.bearer(second["access_token"])
    revoked = world.client.post("/api/v1/auth/sessions/revoke-all", headers=headers2)
    assert revoked.status_code == 200
    assert world.client.get("/api/v1/auth/me", headers=headers2).status_code == 401


def test_admin_deactivate_revokes_sessions_and_lists_login_history(world: ApiWorld) -> None:
    world.seed_role("user_admin", ["user:manage", "role:manage"])
    world.seed_user("hospital.admin", ("user_admin",))
    target = world.seed_user("doctor.target")
    target_pair = world.login("doctor.target")
    admin_pair = world.login("hospital.admin")
    admin_headers = world.bearer(admin_pair["access_token"])
    history = world.client.get(f"/api/v1/users/{target.id}/login-history", headers=admin_headers)
    assert history.status_code == 200
    assert history.json() and history.json()[0]["success"] is True
    deactivated = world.client.post(f"/api/v1/users/{target.id}/deactivate", headers=admin_headers)
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "DISABLED"
    assert world.sessions.sessions[UUID(target_pair["session_id"])]["revoked"] is True
    assert (
        world.client.get(
            "/api/v1/auth/me", headers=world.bearer(target_pair["access_token"])
        ).status_code
        == 401
    )


def test_roles_crud_and_permission_listing(world: ApiWorld) -> None:
    world.seed_role("super_admin", ["role:manage", "user:manage"])
    world.seed_user("super.admin", ("super_admin",))
    user = world.users.get_by_username(Username("super.admin"), HOSPITAL)
    assert user is not None
    world.auth.enroll_totp(EnrollTOTPCommand(user.id, PASSWORD))
    code = pyotp.TOTP(user.totp_secret or "").now()
    pair = world.login("super.admin", totp_code=code)
    headers = world.bearer(pair["access_token"])
    created = world.client.post(
        "/api/v1/roles",
        headers=headers,
        json={"name": "ward_clerk", "description": "Ward clerk"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["hospital_id"] == str(HOSPITAL)
    updated = world.client.put(
        f"/api/v1/roles/{created.json()['id']}/permissions",
        headers=headers,
        json={"permissions": ["patient:read", "billing:read"]},
    )
    assert updated.status_code == 200
    assert updated.json()["permissions"] == ["billing:read", "patient:read"]
    listing = world.client.get("/api/v1/roles", headers=headers)
    assert listing.status_code == 200
    permissions = world.client.get("/api/v1/permissions", headers=headers)
    assert "patient:read" in permissions.json()
    update_event = [e for e in world.audit.events if e.action == "role:permissions_update"][-1]
    assert update_event.before == {"permissions": []}
    assert update_event.after == {"permissions": ["billing:read", "patient:read"]}
