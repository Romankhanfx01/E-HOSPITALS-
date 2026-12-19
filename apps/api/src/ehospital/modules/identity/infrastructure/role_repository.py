"""PostgreSQL role repository (roles are per-hospital)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.identity.domain.ports import RoleRepository
from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.value_objects import Permission, RoleName


class PgRoleRepository(RoleRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any], permissions: set[Permission] | None = None) -> Role:
        m = row._mapping
        role = Role(
            id=UUID(str(m["role_id"])),
            name=RoleName(str(m["code"])),
            description=str(m["description"] or ""),
            hospital_id=UUID(str(m["hospital_id"])),
            is_system_role=bool(m["is_system_role"]),
        )
        if permissions:
            role.set_permissions(permissions)
        return role

    def add(self, role: Role) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.roles
                   (role_id, hospital_id, code, name, description, is_system_role)
                   VALUES (:id, :hospital_id, :code, :name, :description, :system)"""
            ),
            {
                "id": role.id,
                "hospital_id": role.hospital_id,
                "code": role.name.value,
                "name": role.name.value,
                "description": role.description,
                "system": role.is_system_role,
            },
        )

    def save(self, role: Role) -> None:
        self._session.execute(
            text(
                """UPDATE ehospital.roles
                   SET description = :description, is_system_role = :system
                   WHERE role_id = :id AND hospital_id = :hospital_id"""
            ),
            {
                "id": role.id,
                "hospital_id": role.hospital_id,
                "description": role.description,
                "system": role.is_system_role,
            },
        )

    def get(self, role_id: UUID) -> Role | None:
        row = self._session.execute(
            text(
                "SELECT role_id, hospital_id, code, description, is_system_role "
                "FROM ehospital.roles WHERE role_id = :id"
            ),
            {"id": role_id},
        ).first()
        if not row:
            return None
        return self._to_domain(row, self._permissions_for(role_id))

    def get_by_name(self, name: RoleName, hospital_id: UUID) -> Role | None:
        row = self._session.execute(
            text(
                "SELECT role_id, hospital_id, code, description, is_system_role "
                "FROM ehospital.roles WHERE code = :code AND hospital_id = :hospital_id"
            ),
            {"code": name.value, "hospital_id": hospital_id},
        ).first()
        if not row:
            return None
        role = self._to_domain(row)
        role.set_permissions(self._permissions_for(role.id))
        return role

    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Role]:
        rows = self._session.execute(
            text(
                "SELECT role_id, hospital_id, code, description, is_system_role "
                "FROM ehospital.roles WHERE hospital_id = :hospital_id ORDER BY code"
            ),
            {"hospital_id": hospital_id},
        ).all()
        result = []
        for row in rows:
            role = self._to_domain(row)
            role.set_permissions(self._permissions_for(role.id))
            result.append(role)
        return result

    def _permissions_for(self, role_id: UUID) -> set[Permission]:
        rows = self._session.execute(
            text(
                """SELECT p.code FROM ehospital.role_permissions rp
                   JOIN ehospital.permissions p ON p.permission_id = rp.permission_id
                   WHERE rp.role_id = :role_id"""
            ),
            {"role_id": role_id},
        ).all()
        return {Permission(str(row._mapping["code"])) for row in rows}
