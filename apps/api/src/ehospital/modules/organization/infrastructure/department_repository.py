"""PostgreSQL department repository."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.organization.domain.department import Department, DepartmentStatus
from ehospital.modules.organization.domain.ports import DepartmentRepository

_COLUMNS = (
    "department_id, hospital_id, branch_id, code, name, department_type, head_user_id, "
    "opd_days, operating_hours, status, created_at, updated_at"
)


def _json_list(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, (str, bytes, bytearray)):
        loaded: object = json.loads(value)
        return tuple(str(v) for v in loaded) if isinstance(loaded, list) else ()
    return tuple(str(v) for v in value) if isinstance(value, (list, tuple)) else ()


def _json_dict(value: Any) -> dict[str, str]:
    if value is None:
        return {}
    if isinstance(value, (str, bytes, bytearray)):
        loaded: object = json.loads(value)
        return {str(k): str(v) for k, v in loaded.items()} if isinstance(loaded, dict) else {}
    return {str(k): str(v) for k, v in value.items()} if isinstance(value, dict) else {}


class PgDepartmentRepository(DepartmentRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Department:
        m = row._mapping
        return Department(
            id=UUID(str(m["department_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            code=str(m["code"]),
            name=str(m["name"]),
            department_type=m["department_type"],
            head_user_id=UUID(str(m["head_user_id"])) if m["head_user_id"] else None,
            opd_days=_json_list(m["opd_days"]),
            operating_hours=_json_dict(m["operating_hours"]),
            status=DepartmentStatus(str(m["status"])),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
        )

    def add(self, department: Department) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.departments
                   (department_id, hospital_id, branch_id, code, name, department_type,
                    head_user_id, opd_days, operating_hours, status, created_at, updated_at)
                   VALUES (:id, :hospital_id, :branch_id, :code, :name, :department_type,
                           :head_user_id, CAST(:opd_days AS jsonb),
                           CAST(:operating_hours AS jsonb), :status, :created_at, :updated_at)"""
            ),
            self._params(department),
        )

    @staticmethod
    def _params(department: Department) -> dict[str, object]:
        return {
            "id": department.id,
            "hospital_id": department.hospital_id,
            "branch_id": department.branch_id,
            "code": department.code,
            "name": department.name,
            "department_type": department.department_type,
            "head_user_id": department.head_user_id,
            "opd_days": json.dumps(list(department.opd_days)),
            "operating_hours": json.dumps(department.operating_hours),
            "status": department.status.value,
            "created_at": department.created_at,
            "updated_at": department.updated_at,
        }

    def get(self, department_id: UUID) -> Department | None:
        row = self._session.execute(
            text(f"SELECT {_COLUMNS} FROM ehospital.departments WHERE department_id = :id"),  # nosec B608 - static column list; bound params
            {"id": department_id},
        ).first()
        return self._to_domain(row) if row else None

    def get_by_code(self, branch_id: UUID, code: str) -> Department | None:
        row = self._session.execute(
            text(
                f"SELECT {_COLUMNS} FROM ehospital.departments "  # nosec B608 - static column list; bound params
                "WHERE branch_id = :branch_id AND code = :code"
            ),
            {"branch_id": branch_id, "code": code},
        ).first()
        return self._to_domain(row) if row else None

    def list_by_hospital(
        self, hospital_id: UUID, branch_id: UUID | None = None
    ) -> Sequence[Department]:
        if branch_id is None:
            rows = self._session.execute(
                text(
                    f"SELECT {_COLUMNS} FROM ehospital.departments "  # nosec B608 - static column list; bound params
                    "WHERE hospital_id = :hospital_id ORDER BY code"
                ),
                {"hospital_id": hospital_id},
            ).all()
        else:
            rows = self._session.execute(
                text(
                    f"SELECT {_COLUMNS} FROM ehospital.departments "  # nosec B608 - static column list; bound params
                    "WHERE hospital_id = :hospital_id AND branch_id = :branch_id "
                    "ORDER BY code"
                ),
                {"hospital_id": hospital_id, "branch_id": branch_id},
            ).all()
        return [self._to_domain(row) for row in rows]

    def save(self, department: Department) -> None:
        self._session.execute(
            text(
                """UPDATE ehospital.departments SET
                     name = :name, department_type = :department_type,
                     head_user_id = :head_user_id, opd_days = CAST(:opd_days AS jsonb),
                     operating_hours = CAST(:operating_hours AS jsonb),
                     status = :status, updated_at = :updated_at
                   WHERE department_id = :id AND hospital_id = :hospital_id"""
            ),
            self._params(department),
        )

    def delete(self, department_id: UUID) -> None:
        self._session.execute(
            text("DELETE FROM ehospital.departments WHERE department_id = :id"),
            {"id": department_id},
        )

    def is_in_use(self, department_id: UUID) -> bool:
        return bool(
            self._session.execute(
                text(
                    """SELECT EXISTS (
                         SELECT 1 FROM ehospital.staff WHERE department_id = :id
                         UNION ALL
                         SELECT 1 FROM ehospital.doctor_schedules WHERE department_id = :id
                         UNION ALL
                         SELECT 1 FROM ehospital.patient_visits WHERE department_id = :id
                         UNION ALL
                         SELECT 1 FROM ehospital.opd_tokens WHERE department_id = :id
                       )"""
                ),
                {"id": department_id},
            ).scalar_one()
        )
