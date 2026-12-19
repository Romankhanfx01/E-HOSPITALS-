"""PostgreSQL branch lookup used to reject forged branch ids in patient payloads."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.modules.patient.domain.ports import BranchDirectory


class PgBranchDirectory(BranchDirectory):
    def __init__(self, session: Session) -> None:
        self._session = session

    def is_active_branch(self, hospital_id: UUID, branch_id: UUID) -> bool:
        value = self._session.execute(
            text(
                """SELECT 1 FROM ehospital.branches
                   WHERE hospital_id = :hospital_id AND branch_id = :branch_id
                     AND status = 'ACTIVE'"""
            ),
            {"hospital_id": hospital_id, "branch_id": branch_id},
        ).first()
        return value is not None
