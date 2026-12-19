"""TDD tests for UserService (identity application layer)."""

from uuid import uuid4

import pytest

from ehospital.modules.identity.application.actor import ActingUser
from ehospital.modules.identity.application.commands import (
    CreateUserCommand,
    DeactivateUserCommand,
    UnlockUserCommand,
)
from ehospital.modules.identity.application.errors import AuthorizationError, NotFoundError
from ehospital.modules.identity.application.services.user_service import UserService
from ehospital.modules.identity.domain.user import User, UserStatus

HOSPITAL = uuid4()
BRANCH = uuid4()
ACTOR = ActingUser(
    user_id=uuid4(),
    hospital_id=HOSPITAL,
    branch_id=BRANCH,
    roles=frozenset({"hospital_admin"}),
    permissions=frozenset({"user:manage", "role:manage"}),
    correlation_id=str(uuid4()),
)


class FakeUserRepo:
    def __init__(self) -> None:
        self.users: dict = {}

    def add(self, user: User) -> None:
        self.users[user.id] = user

    def get(self, user_id):
        return self.users.get(user_id)

    def get_by_username(self, username, hospital_id=None):
        return next((u for u in self.users.values() if u.username == username), None)

    def get_by_email(self, email, hospital_id=None):
        return next((u for u in self.users.values() if u.email == email), None)

    def list_by_hospital(self, hospital_id, branch_id=None, status=None, limit=50, offset=0):
        return list(self.users.values())[offset : offset + limit]

    def save(self, user: User) -> None:
        self.users[user.id] = user


class FakeUserRoleRepo:
    def __init__(self) -> None:
        self.assignments: list[tuple] = []

    def assign(self, user_id, role_id) -> None:
        self.assignments.append((user_id, role_id))

    def revoke(self, user_id, role_id) -> None:
        pass

    def get_user_roles(self, user_id):
        return []

    def get_role_users(self, role_id):
        return []

    def has_role(self, user_id, role_name):
        return False


class FakeRoleRepo:
    def __init__(self) -> None:
        self.roles = {}

    def add(self, role) -> None:
        self.roles[role.id] = role

    def get(self, role_id):
        return self.roles.get(role_id)

    def get_by_name(self, name, hospital_id):
        return next((r for r in self.roles.values() if r.name == name), None)

    def list_by_hospital(self, hospital_id, include_system=True):
        return list(self.roles.values())

    def save(self, role) -> None:
        self.roles[role.id] = role


def build():
    users = FakeUserRepo()
    user_roles = FakeUserRoleRepo()
    roles = FakeRoleRepo()
    service = UserService(
        user_repo=users,
        user_role_repo=user_roles,
        role_repo=roles,
    )
    return service, users, user_roles, roles


def make_command(**overrides):
    values = {
        "username": "doctor.ahmed",
        "email": "doctor.ahmed@hospital.pk",
        "full_name": "Dr. Ahmed Khan",
        "password": "SecurePass123",
        "hospital_id": HOSPITAL,
        "branch_id": BRANCH,
        "roles": [],
        "department_id": None,
    }
    values.update(overrides)
    return CreateUserCommand(**values)


class TestCreateUser:
    def test_create_user_hashes_password_and_sets_active(self) -> None:
        service, users, *_ = build()
        user = service.create_user(make_command(), ACTOR)
        assert user.username.value == "doctor.ahmed"
        assert user.full_name == "Dr. Ahmed Khan"
        assert user.status == UserStatus.ACTIVE
        assert user.verify_password("SecurePass123") is True
        assert user.password_hash.value != "SecurePass123"
        assert user.id in users.users

    def test_duplicate_username_in_hospital_rejected(self) -> None:
        service, *_ = build()
        service.create_user(make_command(), ACTOR)
        with pytest.raises(ValueError, match="already exists"):
            service.create_user(make_command(email="other@hospital.pk"), ACTOR)

    def test_weak_password_rejected(self) -> None:
        service, *_ = build()
        with pytest.raises(ValueError):
            service.create_user(make_command(password="short"), ACTOR)

    def test_assigns_named_roles(self) -> None:
        service, users, user_roles, roles = build()
        from ehospital.modules.identity.domain.role import Role
        from ehospital.modules.identity.domain.value_objects import RoleName

        role = Role.create(RoleName("doctor"), "Doctor", HOSPITAL)
        roles.add(role)
        user = service.create_user(make_command(roles=["doctor"]), ACTOR)
        assert (user.id, role.id) in user_roles.assignments


class TestDeactivate:
    def test_deactivate_marks_inactive(self) -> None:
        service, users, *_ = build()
        user = service.create_user(make_command(), ACTOR)
        service.deactivate_user(DeactivateUserCommand(user.id, ACTOR.user_id), ACTOR)
        assert users.get(user.id).status == UserStatus.INACTIVE

    def test_deactivate_unknown_user_raises(self) -> None:
        service, *_ = build()
        with pytest.raises(NotFoundError):
            service.deactivate_user(DeactivateUserCommand(uuid4(), ACTOR.user_id), ACTOR)


class TestUnlock:
    def test_unlock_clears_lockout(self) -> None:
        service, users, *_ = build()
        user = service.create_user(make_command(), ACTOR)
        stored = users.get(user.id)
        for _ in range(5):
            stored.record_failed_login()
        assert stored.status == UserStatus.LOCKED
        service.unlock_user(UnlockUserCommand(user.id, ACTOR.user_id), ACTOR)
        assert stored.status == UserStatus.ACTIVE
        assert stored.failed_login_attempts.value == 0


class TestTenantAndPrivilegeChecks:
    def test_create_user_in_another_hospital_is_forbidden(self) -> None:
        service, *_ = build()
        with pytest.raises(AuthorizationError):
            service.create_user(make_command(hospital_id=uuid4()), ACTOR)

    def test_admin_cannot_grant_super_admin_role(self) -> None:
        service, *_ = build()
        with pytest.raises(AuthorizationError):
            service.create_user(make_command(roles=["super_admin"]), ACTOR)

    def test_deactivate_user_of_other_hospital_is_not_found(self) -> None:
        service, users, *_ = build()
        user = service.create_user(make_command(), ACTOR)
        user.hospital_id = uuid4()
        with pytest.raises(NotFoundError):
            service.deactivate_user(DeactivateUserCommand(user.id, ACTOR.user_id), ACTOR)

    def test_cannot_deactivate_self(self) -> None:
        service, users, *_ = build()
        me = ACTOR
        user = service.create_user(make_command(), me)
        admin_actor = ActingUser(
            user_id=user.id,
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            roles=frozenset({"hospital_admin"}),
            permissions=frozenset({"user:manage", "role:manage"}),
            correlation_id=str(uuid4()),
        )
        with pytest.raises(AuthorizationError):
            service.deactivate_user(DeactivateUserCommand(user.id, user.id), admin_actor)

    def test_assign_role_requires_role_manage(self) -> None:
        service, users, user_roles, roles = build()
        from ehospital.modules.identity.domain.role import Role
        from ehospital.modules.identity.domain.value_objects import RoleName

        role = Role.create(RoleName("doctor"), "Doctor", HOSPITAL)
        roles.add(role)
        target = service.create_user(make_command(), ACTOR)
        weak_actor = ActingUser(
            user_id=uuid4(),
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            roles=frozenset({"hospital_admin"}),
            permissions=frozenset({"user:manage"}),
            correlation_id=str(uuid4()),
        )
        with pytest.raises(AuthorizationError):
            service.assign_role(target.id, role.id, weak_actor)
