"""Authenticated principal shared by every module's application layer."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

PRIVILEGED_ROLE_CODES: frozenset[str] = frozenset({"super_admin", "hospital_admin"})


@dataclass(frozen=True, slots=True)
class ActingUser:
    """Tenant-scoped principal plus its server-resolved roles and permissions."""

    user_id: UUID
    hospital_id: UUID
    branch_id: UUID
    roles: frozenset[str]
    permissions: frozenset[str]
    correlation_id: str

    @property
    def is_super_admin(self) -> bool:
        return "super_admin" in self.roles

    @property
    def is_hospital_admin(self) -> bool:
        return "hospital_admin" in self.roles

    def can(self, permission: str) -> bool:
        return permission in self.permissions

    @classmethod
    def new_correlation_id(cls) -> str:
        return str(uuid4())
