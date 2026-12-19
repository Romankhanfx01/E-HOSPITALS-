"""PostgreSQL user-role assignment repository."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.modules.identity.domain.ports import UserRoleRepository
from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.user import User
from ehospital.modules.identity.domain.value_objects import RoleName


class PgUserRoleRepository(UserRoleRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def assign(self, user_id: UUID, role_id: UUID) -> None:
        user = self._session.execute(
            text("SELECT hospital_id FROM ehospital.users WHERE user_id = :id"),
            {"id": user_id},
        ).first()
        if not user:
            raise ValueError("User not found")
        role = self._session.execute(
            text("SELECT hospital_id FROM ehospital.roles WHERE role_id = :id"),
            {"id": role_id},
        ).first()
        if not role or role._mapping["hospital_id"] != user._mapping["hospital_id"]:
            raise ValueError("Role does not belong to the user's hospital")
        self._session.execute(
            text(
                """INSERT INTO ehospital.user_roles
                   (hospital_id, user_id, role_id, effective_from)
                   VALUES (:hospital_id, :user_id, :role_id, now())
                   ON CONFLICT (user_id, role_id, effective_from) DO NOTHING"""
            ),
            {
                "hospital_id": user._mapping["hospital_id"],
                "user_id": user_id,
                "role_id": role_id,
            },
        )

    def revoke(self, user_id: UUID, role_id: UUID) -> None:
        self._session.execute(
            text(
                """UPDATE ehospital.user_roles SET effective_to = now()
                   WHERE user_id = :user_id AND role_id = :role_id AND effective_to IS NULL"""
            ),
            {"user_id": user_id, "role_id": role_id},
        )

    def get_user_roles(self, user_id: UUID) -> Sequence[Role]:
        rows = self._session.execute(
            text(
                """SELECT r.role_id, r.hospital_id, r.code, r.description, r.is_system_role
                   FROM ehospital.user_roles ur
                   JOIN ehospital.roles r ON r.role_id = ur.role_id
                   WHERE ur.user_id = :user_id AND ur.effective_to IS NULL
                     AND (ur.effective_from IS NULL OR ur.effective_from <= now())
                   ORDER BY r.code"""
            ),
            {"user_id": user_id},
        ).all()
        return [
            Role(
                id=UUID(str(row._mapping["role_id"])),
                name=RoleName(str(row._mapping["code"])),
                description=str(row._mapping["description"] or ""),
                hospital_id=UUID(str(row._mapping["hospital_id"])),
                is_system_role=bool(row._mapping["is_system_role"]),
            )
            for row in rows
        ]

    def get_role_users(self, role_id: UUID) -> Sequence[User]:
        from ehospital.modules.identity.infrastructure.user_repository import (
            PgUserRepository,
        )

        rows = self._session.execute(
            text(
                "SELECT u.user_id, u.hospital_id, u.branch_id, u.username, u.email, "
                "u.full_name, u.password_hash, u.status, u.failed_login_attempts, "
                "u.totp_secret, u.totp_enrolled_at, u.last_login_at, u.must_change_password, "
                "u.created_at, u.updated_at "
                "FROM ehospital.user_roles ur "
                "JOIN ehospital.users u ON u.user_id = ur.user_id "
                "WHERE ur.role_id = :role_id AND ur.effective_to IS NULL "
                "AND u.email IS NOT NULL"
            ),
            {"role_id": role_id},
        ).all()
        return [PgUserRepository._to_domain(row) for row in rows]

    def has_role(self, user_id: UUID, role_name: RoleName) -> bool:
        row = self._session.execute(
            text(
                """SELECT 1 FROM ehospital.user_roles ur
                   JOIN ehospital.roles r ON r.role_id = ur.role_id
                   WHERE ur.user_id = :user_id AND r.code = :code AND ur.effective_to IS NULL
                   LIMIT 1"""
            ),
            {"user_id": user_id, "code": role_name.value},
        ).first()
        return row is not None
