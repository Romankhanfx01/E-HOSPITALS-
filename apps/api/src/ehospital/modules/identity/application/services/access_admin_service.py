"""Role and permission administration service (tenant-scoped, audited)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from ehospital.modules.identity.application.actor import ActingUser
from ehospital.modules.identity.application.commands import CreateRoleCommand
from ehospital.modules.identity.application.errors import AuthorizationError, NotFoundError
from ehospital.modules.identity.domain.ports import PermissionRepository, RoleRepository
from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.value_objects import Permission, RoleName
from ehospital.shared.audit import AuditEvent, AuditWriter


def _correlation(actor: ActingUser) -> str:
    try:
        UUID(actor.correlation_id)
    except ValueError:
        from uuid import uuid4

        return str(uuid4())
    return actor.correlation_id


@dataclass(slots=True)
class RoleAdminService:
    """Manage roles and role-permission mappings for the actor's hospital."""

    role_repo: RoleRepository
    permission_repo: PermissionRepository
    audit_writer: AuditWriter | None = None

    def _require(self, actor: ActingUser, permission: str) -> None:
        if not actor.can(permission):
            raise AuthorizationError(f"Missing permission: {permission}")

    def _audit(
        self,
        actor: ActingUser,
        action: str,
        entity_id: UUID | None,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
    ) -> None:
        if self.audit_writer is None:
            return
        self.audit_writer.append(
            AuditEvent(
                actor=str(actor.user_id),
                action=action,
                entity_type="roles",
                entity_id=entity_id,
                before=before,
                after=after,
                reason=None,
                correlation_id=_correlation(actor),
                hospital_id=actor.hospital_id,
                branch_id=actor.branch_id,
            )
        )

    def create_role(self, cmd: CreateRoleCommand, actor: ActingUser) -> Role:
        self._require(actor, "role:manage")
        if cmd.hospital_id is not None and cmd.hospital_id != actor.hospital_id:
            raise AuthorizationError("Cannot create a role in another hospital")
        if cmd.is_system_role and not actor.is_super_admin:
            raise AuthorizationError("Only a Super Admin may create system roles")
        name = RoleName(cmd.name)
        if self.role_repo.get_by_name(name, actor.hospital_id) is not None:
            raise ValueError(f"Role '{name.value}' already exists")
        role = Role.create(
            name=name,
            description=cmd.description,
            hospital_id=actor.hospital_id,
            is_system_role=cmd.is_system_role,
        )
        self.role_repo.add(role)
        self._audit(
            actor,
            "role:create",
            role.id,
            after={"name": role.name.value, "is_system_role": role.is_system_role},
        )
        return role

    def list_roles(self, actor: ActingUser) -> Sequence[Role]:
        self._require(actor, "role:manage")
        return self.role_repo.list_by_hospital(actor.hospital_id)

    def set_role_permissions(
        self,
        role_id: UUID,
        permission_codes: list[str],
        actor: ActingUser,
    ) -> Role:
        self._require(actor, "role:manage")
        role = self.role_repo.get(role_id)
        if role is None or role.hospital_id != actor.hospital_id:
            raise NotFoundError("Role not found")
        if role.is_system_role and not actor.is_super_admin:
            raise AuthorizationError("Only a Super Admin may change system role permissions")
        requested: set[Permission] = set()
        for code in permission_codes:
            try:
                requested.add(Permission(code))
            except ValueError as exc:
                raise ValueError(f"Malformed permission code '{code}': {exc}") from exc
        before = sorted(p.value for p in self.permission_repo.get_role_permissions(role_id))
        # Raises ValueError for unknown codes; nothing is replaced in that case.
        self.permission_repo.set_role_permissions(role_id, requested)
        persisted = self.permission_repo.get_role_permissions(role_id)
        role.set_permissions(persisted)
        self._audit(
            actor,
            "role:permissions_update",
            role_id,
            before={"permissions": before},
            after={"permissions": sorted(p.value for p in persisted)},
        )
        return role
