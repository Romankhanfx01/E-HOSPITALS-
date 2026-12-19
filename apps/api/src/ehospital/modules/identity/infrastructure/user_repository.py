"""PostgreSQL user repository."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.identity.domain.ports import UserRepository
from ehospital.modules.identity.domain.user import User, UserStatus
from ehospital.modules.identity.domain.value_objects import (
    Email,
    FailedLoginAttempts,
    PasswordHash,
    Username,
)


class PgUserRepository(UserRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> User:
        m = row._mapping
        return User(
            id=UUID(str(m["user_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])) if m["branch_id"] else UUID(int=0),
            username=Username(str(m["username"])),
            email=Email(str(m["email"] or "")),
            full_name=str(m["full_name"] or ""),
            password_hash=PasswordHash(str(m["password_hash"])),
            status=UserStatus(str(m["status"])),
            failed_login_attempts=FailedLoginAttempts(int(m["failed_login_attempts"] or 0)),
            totp_secret=m["totp_secret"],
            totp_enrolled_at=m["totp_enrolled_at"],
            last_login_at=m["last_login_at"],
            created_at=m["created_at"],
            updated_at=m["updated_at"],
            must_change_password=bool(m["must_change_password"]),
        )

    def add(self, user: User) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.users
                   (user_id, hospital_id, branch_id, username, email, full_name,
                    password_hash, status, failed_login_attempts, totp_secret,
                    totp_enrolled_at, last_login_at, must_change_password,
                    created_at, updated_at)
                   VALUES (:id, :hospital_id, :branch_id, :username, :email, :full_name,
                    :password_hash, :status, :failed, :totp_secret, :totp_enrolled_at,
                    :last_login_at, :must_change_password, :created_at, :updated_at)"""
            ),
            self._params(user),
        )

    def save(self, user: User) -> None:
        self._session.execute(
            text(
                """UPDATE ehospital.users SET
                    full_name = :full_name, email = :email, status = :status,
                    failed_login_attempts = :failed, totp_secret = :totp_secret,
                    totp_enrolled_at = :totp_enrolled_at, last_login_at = :last_login_at,
                    password_hash = :password_hash,
                    must_change_password = :must_change_password,
                    updated_at = :updated_at
                   WHERE user_id = :id AND hospital_id = :hospital_id
                     AND email IS NOT NULL"""
            ),
            self._params(user),
        )

    @staticmethod
    def _params(user: User) -> dict[str, object]:
        return {
            "id": user.id,
            "hospital_id": user.hospital_id,
            "branch_id": user.branch_id,
            "username": user.username.value,
            "email": user.email.value,
            "full_name": user.full_name,
            "password_hash": user.password_hash.value,
            "status": user.status.value,
            "failed": user.failed_login_attempts.value,
            "totp_secret": user.totp_secret,
            "totp_enrolled_at": user.totp_enrolled_at,
            "last_login_at": user.last_login_at,
            "must_change_password": user.must_change_password,
            "created_at": user.created_at,
            "updated_at": user.updated_at,
        }

    def get(self, user_id: UUID) -> User | None:
        row = self._session.execute(
            text(
                "SELECT user_id, hospital_id, branch_id, username, email, full_name, "
                "password_hash, status, failed_login_attempts, totp_secret, totp_enrolled_at, "
                "last_login_at, must_change_password, created_at, updated_at "
                "FROM ehospital.users WHERE user_id = :id AND email IS NOT NULL"
            ),
            {"id": user_id},
        ).first()
        return self._to_domain(row) if row else None

    def get_by_username(self, username: Username, hospital_id: UUID | None = None) -> User | None:
        params: dict[str, object] = {"username": username.value}
        if hospital_id is None:
            sql = text(
                "SELECT user_id, hospital_id, branch_id, username, email, full_name, "
                "password_hash, status, failed_login_attempts, totp_secret, totp_enrolled_at, "
                "last_login_at, must_change_password, created_at, updated_at "
                "FROM ehospital.users WHERE username = :username AND email IS NOT NULL"
            )
        else:
            sql = text(
                "SELECT user_id, hospital_id, branch_id, username, email, full_name, "
                "password_hash, status, failed_login_attempts, totp_secret, totp_enrolled_at, "
                "last_login_at, must_change_password, created_at, updated_at "
                "FROM ehospital.users WHERE username = :username AND email IS NOT NULL "
                "AND hospital_id = :hospital_id"
            )
            params["hospital_id"] = hospital_id
        row = self._session.execute(sql, params).first()
        return self._to_domain(row) if row else None

    def get_by_email(self, email: Email, hospital_id: UUID | None = None) -> User | None:
        params: dict[str, object] = {"email": email.value}
        if hospital_id is None:
            sql = text(
                "SELECT user_id, hospital_id, branch_id, username, email, full_name, "
                "password_hash, status, failed_login_attempts, totp_secret, totp_enrolled_at, "
                "last_login_at, must_change_password, created_at, updated_at "
                "FROM ehospital.users WHERE email = :email"
            )
        else:
            sql = text(
                "SELECT user_id, hospital_id, branch_id, username, email, full_name, "
                "password_hash, status, failed_login_attempts, totp_secret, totp_enrolled_at, "
                "last_login_at, must_change_password, created_at, updated_at "
                "FROM ehospital.users WHERE email = :email AND hospital_id = :hospital_id"
            )
            params["hospital_id"] = hospital_id
        row = self._session.execute(sql, params).first()
        return self._to_domain(row) if row else None

    def list_by_hospital(
        self,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: UserStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[User]:
        rows = self._session.execute(
            text(
                "SELECT user_id, hospital_id, branch_id, username, email, full_name, "
                "password_hash, status, failed_login_attempts, totp_secret, totp_enrolled_at, "
                "last_login_at, must_change_password, created_at, updated_at "
                "FROM ehospital.users WHERE hospital_id = :hospital_id "
                "AND email IS NOT NULL "
                "AND (CAST(:branch_id AS uuid) IS NULL OR branch_id = CAST(:branch_id AS uuid)) "
                "AND (CAST(:status AS text) IS NULL OR status = CAST(:status AS text)) "
                "ORDER BY username LIMIT :limit OFFSET :offset"
            ),
            {
                "hospital_id": hospital_id,
                "branch_id": branch_id,
                "status": status.value if status is not None else None,
                "limit": limit,
                "offset": offset,
            },
        ).all()
        return [self._to_domain(row) for row in rows]
