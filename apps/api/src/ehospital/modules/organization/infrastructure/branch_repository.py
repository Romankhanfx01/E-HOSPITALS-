"""PostgreSQL branch repository."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.organization.domain.branch import Branch, BranchStatus
from ehospital.modules.organization.domain.ports import BranchRepository

_COLUMNS = "branch_id, hospital_id, code, name, address, phone, status, created_at, updated_at"


class PgBranchRepository(BranchRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Branch:
        m = row._mapping
        return Branch(
            id=UUID(str(m["branch_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            code=str(m["code"]),
            name=str(m["name"]),
            address=m["address"],
            phone=m["phone"],
            status=BranchStatus(str(m["status"])),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
        )

    def add(self, branch: Branch) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.branches
                   (branch_id, hospital_id, code, name, address, phone, status,
                    created_at, updated_at)
                   VALUES (:id, :hospital_id, :code, :name, :address, :phone, :status,
                           :created_at, :updated_at)"""
            ),
            {
                "id": branch.id,
                "hospital_id": branch.hospital_id,
                "code": branch.code,
                "name": branch.name,
                "address": branch.address,
                "phone": branch.phone,
                "status": branch.status.value,
                "created_at": branch.created_at,
                "updated_at": branch.updated_at,
            },
        )

    def _one(self, sql: str, params: dict[str, object]) -> Branch | None:
        row = self._session.execute(text(sql), params).first()
        return self._to_domain(row) if row else None

    def get(self, branch_id: UUID) -> Branch | None:
        return self._one(
            f"SELECT {_COLUMNS} FROM ehospital.branches WHERE branch_id = :id",  # nosec B608 - static column list; bound params
            {"id": branch_id},
        )

    def get_by_code(self, hospital_id: UUID, code: str) -> Branch | None:
        return self._one(
            f"SELECT {_COLUMNS} FROM ehospital.branches "  # nosec B608 - static column list; bound params
            "WHERE hospital_id = :hospital_id AND code = :code",
            {"hospital_id": hospital_id, "code": code},
        )

    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Branch]:
        rows = self._session.execute(
            text(
                f"SELECT {_COLUMNS} FROM ehospital.branches "  # nosec B608 - static column list; bound params
                "WHERE hospital_id = :hospital_id ORDER BY code"
            ),
            {"hospital_id": hospital_id},
        ).all()
        return [self._to_domain(row) for row in rows]

    def save(self, branch: Branch) -> None:
        self._session.execute(
            text(
                """UPDATE ehospital.branches SET
                     name = :name, address = :address, phone = :phone, status = :status,
                     updated_at = :updated_at
                   WHERE branch_id = :id AND hospital_id = :hospital_id"""
            ),
            {
                "id": branch.id,
                "hospital_id": branch.hospital_id,
                "name": branch.name,
                "address": branch.address,
                "phone": branch.phone,
                "status": branch.status.value,
                "updated_at": branch.updated_at,
            },
        )
