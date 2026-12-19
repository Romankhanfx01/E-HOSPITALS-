"""Role domain entity."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from ehospital.modules.identity.domain.value_objects import Permission, RoleName


@dataclass(slots=True)
class Role:
    """Role aggregate root.

    Roles are always owned by a hospital (the baseline schema enforces
    ``UNIQUE(hospital_id, role_id)`` for ``user_roles``). Built-in roles
    provisioned for a hospital are flagged ``is_system_role`` so that only a
    Super Admin may change their permissions.
    """

    id: UUID
    name: RoleName
    description: str
    hospital_id: UUID
    is_system_role: bool = False
    permissions: set[Permission] = field(default_factory=set)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        name: RoleName,
        description: str,
        hospital_id: UUID,
        is_system_role: bool = False,
    ) -> Role:
        """Factory method to create a new role."""
        return cls(
            id=uuid4(),
            name=name,
            description=description.strip(),
            hospital_id=hospital_id,
            is_system_role=is_system_role,
        )

    def add_permission(self, permission: Permission) -> None:
        """Add a permission to this role."""
        self.permissions.add(permission)

    def remove_permission(self, permission: Permission) -> None:
        """Remove a permission from this role."""
        self.permissions.discard(permission)

    def set_permissions(self, permissions: set[Permission]) -> None:
        """Replace all permissions for this role."""
        self.permissions = set(permissions)

    def has_permission(self, permission_str: str) -> bool:
        """Check if this role has a specific permission."""
        return any(p.value == permission_str for p in self.permissions)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Role):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
