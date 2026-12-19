"""PostgreSQL permission repository."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from ehospital.modules.identity.domain.ports import PermissionRepository
from ehospital.modules.identity.domain.value_objects import Permission


class PgPermissionRepository(PermissionRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_all_permissions(self) -> Sequence[Permission]:
        rows = self._session.execute(
            text("SELECT code FROM ehospital.permissions ORDER BY code")
        ).all()
        return [Permission(str(row._mapping["code"])) for row in rows]

    def get_by_codes(self, codes: set[str]) -> set[Permission]:
        found: set[Permission] = set()
        for code in codes:
            row = self._session.execute(
                text("SELECT code FROM ehospital.permissions WHERE code = :code"),
                {"code": code},
            ).first()
            if row is not None:
                found.add(Permission(str(row._mapping["code"])))
        return found

    def role_id_by_code(self, code: str, hospital_id: UUID) -> UUID | None:
        row = self._session.execute(
            text(
                "SELECT role_id FROM ehospital.roles "
                "WHERE code = :code AND hospital_id = :hospital_id LIMIT 1"
            ),
            {"code": code, "hospital_id": hospital_id},
        ).first()
        return UUID(str(row._mapping["role_id"])) if row else None

    def get_role_permissions(self, role_id: UUID) -> set[Permission]:
        rows = self._session.execute(
            text(
                """SELECT p.code FROM ehospital.role_permissions rp
                   JOIN ehospital.permissions p ON p.permission_id = rp.permission_id
                   WHERE rp.role_id = :role_id"""
            ),
            {"role_id": role_id},
        ).all()
        return {Permission(str(row._mapping["code"])) for row in rows}

    def set_role_permissions(self, role_id: UUID, permissions: set[Permission]) -> None:
        # Validate against the catalogue before replacing anything.
        known = {p.value for p in self.get_by_codes({p.value for p in permissions})}
        unknown = sorted(p.value for p in permissions if p.value not in known)
        if unknown:
            raise ValueError(f"Unknown permission code(s): {', '.join(unknown)}")
        # Delete-then-insert must run inside the caller's transaction.
        self._session.execute(
            text("DELETE FROM ehospital.role_permissions WHERE role_id = :role_id"),
            {"role_id": role_id},
        )
        for permission in permissions:
            result = cast(
                CursorResult[Any],
                self._session.execute(
                    text(
                        """INSERT INTO ehospital.role_permissions (role_id, permission_id)
                           SELECT :role_id, permission_id FROM ehospital.permissions
                           WHERE code = :code"""
                    ),
                    {"role_id": role_id, "code": permission.value},
                ),
            )
            if result.rowcount != 1:
                raise ValueError(f"Unknown permission code: {permission.value}")
