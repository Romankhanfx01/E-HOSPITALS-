"""User management application service (tenant-scoped, audited)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from ehospital.modules.identity.application.actor import PRIVILEGED_ROLE_CODES, ActingUser
from ehospital.modules.identity.application.commands import (
    CreateUserCommand,
    DeactivateUserCommand,
    UnlockUserCommand,
)
from ehospital.modules.identity.application.errors import AuthorizationError, NotFoundError
from ehospital.modules.identity.domain.password_policy import PasswordPolicy
from ehospital.modules.identity.domain.ports import (
    DepartmentRepository,
    RoleRepository,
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
    Username,
)
from ehospital.shared.audit import AuditEvent, AuditWriter


def _correlation(actor: ActingUser) -> str:
    try:
        UUID(actor.correlation_id)
    except ValueError:
        from uuid import uuid4

        return str(uuid4())
    return actor.correlation_id


@dataclass(slots=True)
class UserService:
    """Create, list and administer user accounts within one hospital."""

    user_repo: UserRepository
    user_role_repo: UserRoleRepository
    role_repo: RoleRepository
    audit_writer: AuditWriter | None = None
    session_repo: SessionRepository | None = None
    department_repo: DepartmentRepository | None = None

    def _require(self, actor: ActingUser, permission: str) -> None:
        if not actor.can(permission):
            raise AuthorizationError(f"Missing permission: {permission}")

    def _audit(
        self,
        actor: ActingUser,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
        reason: str | None = None,
    ) -> None:
        if self.audit_writer is None:
            return
        self.audit_writer.append(
            AuditEvent(
                actor=str(actor.user_id),
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                before=before,
                after=after,
                reason=reason,
                correlation_id=_correlation(actor),
                hospital_id=actor.hospital_id,
                branch_id=actor.branch_id,
            )
        )

    def _tenant_user(self, user_id: UUID, actor: ActingUser) -> User:
        user = self.user_repo.get(user_id)
        if user is None or user.hospital_id != actor.hospital_id:
            raise NotFoundError("User not found")
        return user

    def _check_role_grant(self, actor: ActingUser, role_codes: list[str]) -> None:
        privileged = [code for code in role_codes if code in PRIVILEGED_ROLE_CODES]
        if not privileged:
            return
        if not actor.can("role:manage"):
            raise AuthorizationError("Assigning privileged roles requires role:manage")
        if "super_admin" in privileged and not actor.is_super_admin:
            raise AuthorizationError("Only a Super Admin may grant the Super Admin role")

    def create_user(self, cmd: CreateUserCommand, actor: ActingUser) -> User:
        self._require(actor, "user:manage")
        if cmd.hospital_id != actor.hospital_id:
            raise AuthorizationError("Cannot create a user in another hospital")
        role_codes = list(cmd.roles or [])
        self._check_role_grant(actor, role_codes)

        username = Username(cmd.username)
        existing = self.user_repo.get_by_username(username, actor.hospital_id)
        if existing is not None:
            raise ValueError(f"User with username '{cmd.username}' already exists")
        PasswordPolicy.validate(cmd.password, username=cmd.username)
        password_hash = PasswordHash.from_plain(cmd.password)

        user = User.create(
            username=str(username),
            email=Email(cmd.email),
            full_name=cmd.full_name,
            password_hash=password_hash,
            hospital_id=actor.hospital_id,
            branch_id=cmd.branch_id,
            must_change_password=True,
        )
        self.user_repo.add(user)

        for role_code in role_codes:
            role = self.role_repo.get_by_name(RoleName(role_code), actor.hospital_id)
            if role is None:
                raise ValueError(f"Role '{role_code}' does not exist")
            self.user_role_repo.assign(user.id, role.id)

        if cmd.department_id is not None:
            if self.department_repo is None:
                raise ValueError("Department assignment is not configured")
            department = self.department_repo.get(cmd.department_id)
            if department is None or department.hospital_id != actor.hospital_id:
                raise ValueError("Department does not belong to this hospital")
            self.department_repo.assign_user_department(
                actor.hospital_id, user.id, cmd.department_id, actor.user_id
            )

        self._audit(
            actor,
            "user:create",
            "users",
            user.id,
            after={
                "username": user.username.value,
                "status": user.status.value,
                "roles": role_codes,
            },
        )
        return user

    def get_user(self, user_id: UUID, actor: ActingUser) -> User:
        self._require(actor, "user:manage")
        return self._tenant_user(user_id, actor)

    def list_users(
        self,
        actor: ActingUser,
        branch_id: UUID | None = None,
        status: UserStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[User]:
        self._require(actor, "user:manage")
        return list(
            self.user_repo.list_by_hospital(
                hospital_id=actor.hospital_id,
                branch_id=branch_id,
                status=status,
                limit=limit,
                offset=offset,
            )
        )

    def deactivate_user(self, cmd: DeactivateUserCommand, actor: ActingUser) -> User:
        self._require(actor, "user:manage")
        user = self._tenant_user(cmd.user_id, actor)
        if user.id == actor.user_id:
            raise AuthorizationError("You cannot deactivate your own account")
        target_roles = {r.name.value for r in self.user_role_repo.get_user_roles(user.id)}
        if "super_admin" in target_roles and not actor.is_super_admin:
            raise AuthorizationError("Only a Super Admin may deactivate a Super Admin")
        user.deactivate()
        self.user_repo.save(user)
        if self.session_repo is not None:
            self.session_repo.revoke_user_sessions(user.id, reason="user_deactivated")
        self._audit(actor, "user:deactivate", "users", user.id, after={"status": user.status.value})
        return user

    def unlock_user(self, cmd: UnlockUserCommand, actor: ActingUser) -> User:
        self._require(actor, "user:manage")
        user = self._tenant_user(cmd.user_id, actor)
        if user.status != UserStatus.LOCKED:
            raise ValueError("User is not locked")
        user.unlock(cmd.unlocked_by)
        self.user_repo.save(user)
        self._audit(actor, "user:unlock", "users", user.id, after={"status": user.status.value})
        return user

    def _tenant_role(self, role_id: UUID, actor: ActingUser) -> Role:
        role = self.role_repo.get(role_id)
        if role is None or role.hospital_id != actor.hospital_id:
            raise NotFoundError("Role not found")
        return role

    def assign_role(self, user_id: UUID, role_id: UUID, actor: ActingUser) -> None:
        self._require(actor, "user:manage")
        self._require(actor, "role:manage")
        user = self._tenant_user(user_id, actor)
        role = self._tenant_role(role_id, actor)
        if user.id == actor.user_id:
            raise AuthorizationError("You cannot change your own roles")
        code = role.name.value
        if code in PRIVILEGED_ROLE_CODES:
            if code == "super_admin" and not actor.is_super_admin:
                raise AuthorizationError("Only a Super Admin may grant the Super Admin role")
            if code == "hospital_admin" and not (
                actor.is_super_admin or "hospital_admin" in actor.roles
            ):
                raise AuthorizationError("Insufficient privilege to grant hospital_admin")
        self.user_role_repo.assign(user.id, role.id)
        self._audit(
            actor,
            "user:role_assign",
            "user_roles",
            user.id,
            after={"role_id": str(role.id), "role": code},
        )

    def revoke_role(self, user_id: UUID, role_id: UUID, actor: ActingUser) -> None:
        self._require(actor, "user:manage")
        self._require(actor, "role:manage")
        user = self._tenant_user(user_id, actor)
        role = self._tenant_role(role_id, actor)
        if user.id == actor.user_id:
            raise AuthorizationError("You cannot change your own roles")
        self.user_role_repo.revoke(user.id, role.id)
        self._audit(
            actor,
            "user:role_revoke",
            "user_roles",
            user.id,
            before={"role_id": str(role.id), "role": role.name.value},
        )

    def has_permission(self, user_id: UUID, permission_code: str) -> bool:
        """Resolve whether a user's roles grant the given permission."""
        roles = self.user_role_repo.get_user_roles(user_id)
        return any(role.has_permission(permission_code) for role in roles)
