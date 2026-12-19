"""Read-only PostgreSQL directory check for hospital-scoped users."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.modules.organization.domain.ports import UserDirectoryPort


class PgUserDirectory(UserDirectoryPort):
    def __init__(self, session: Session) -> None:
        self._session = session

    def user_in_hospital(self, user_id: UUID, hospital_id: UUID) -> bool:
        return bool(
            self._session.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM ehospital.users "
                    "WHERE user_id = :user_id AND hospital_id = :hospital_id)"
                ),
                {"user_id": user_id, "hospital_id": hospital_id},
            ).scalar_one()
        )
