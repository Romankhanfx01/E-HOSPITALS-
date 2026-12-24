"""PostgreSQL repository for laboratory critical values (Phase 3.5)."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError

from .critical_values_domain import LabCriticalValue
from .critical_values_ports import LabCriticalValueRepository


class PgLabCriticalValueRepository(LabCriticalValueRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_value(row: Row[Any]) -> LabCriticalValue:
        m = row._mapping
        return LabCriticalValue(
            critical_value_id=UUID(str(m["critical_value_id"])),
            lab_result_id=UUID(str(m["lab_result_id"])),
            lab_order_item_id=UUID(str(m["lab_order_item_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            parameter_id=UUID(str(m["parameter_id"])),
            value_numeric=m["value_numeric"],
            value_text=m["value_text"],
            unit=m["unit"],
            status=str(m["status"]),
            acknowledged_by=UUID(str(m["acknowledged_by"])) if m["acknowledged_by"] else None,
            acknowledged_at=m["acknowledged_at"],
            acknowledged_note=m["acknowledged_note"],
            resolved_by=UUID(str(m["resolved_by"])) if m["resolved_by"] else None,
            resolved_at=m["resolved_at"],
            resolved_note=m["resolved_note"],
            version=int(m["version"]),
        )

    def add(self, value: LabCriticalValue) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.lab_critical_values "
                "(critical_value_id, lab_result_id, lab_order_item_id, hospital_id, branch_id, "
                "parameter_id, value_numeric, value_text, unit, status, "
                "acknowledged_by, acknowledged_at, acknowledged_note, version, "
                "created_at, updated_at) "
                "VALUES (:id, :rid, :oi, :h, :b, :pid, :vn, :vt, :u, :s, "
                ":ab, :aa, :an, :ver, now(), now())"
            ),
            {
                "id": str(value.critical_value_id),
                "rid": str(value.lab_result_id),
                "oi": str(value.lab_order_item_id),
                "h": str(value.hospital_id),
                "b": str(value.branch_id),
                "pid": str(value.parameter_id),
                "vn": value.value_numeric,
                "vt": value.value_text,
                "u": value.unit,
                "s": value.status,
                "ab": str(value.acknowledged_by) if value.acknowledged_by else None,
                "aa": value.acknowledged_at,
                "an": value.acknowledged_note,
                "ver": value.version,
            },
        )

    def get(
        self, critical_value_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> LabCriticalValue | None:
        row = self._session.execute(
            text(
                "SELECT critical_value_id, lab_result_id, lab_order_item_id, "
                "hospital_id, branch_id, parameter_id, value_numeric, value_text, "
                "unit, status, acknowledged_by, acknowledged_at, "
                "acknowledged_note, resolved_by, resolved_at, resolved_note, version "
                "FROM ehospital.lab_critical_values "
                "WHERE critical_value_id = :id AND hospital_id = :h AND branch_id = :b"
            ),
            {"id": str(critical_value_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        if row is None:
            return None
        return self._to_value(row)

    def list_unacknowledged(self, *, hospital_id: UUID, branch_id: UUID) -> list[LabCriticalValue]:
        rows = self._session.execute(
            text(
                "SELECT critical_value_id, lab_result_id, lab_order_item_id, "
                "hospital_id, branch_id, parameter_id, value_numeric, value_text, "
                "unit, status, acknowledged_by, acknowledged_at, "
                "acknowledged_note, resolved_by, resolved_at, resolved_note, version "
                "FROM ehospital.lab_critical_values "
                "WHERE hospital_id = :h AND branch_id = :b AND status = 'UNACKNOWLEDGED' "
                "ORDER BY created_at DESC"
            ),
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [self._to_value(r) for r in rows]

    def update(self, value: LabCriticalValue, *, expected_version: int) -> LabCriticalValue:
        res = self._session.execute(
            text(
                "UPDATE ehospital.lab_critical_values SET status = :s, acknowledged_by = :ab, "
                "acknowledged_at = :aa, acknowledged_note = :an, "
                "resolved_by = :rb, resolved_at = :ra, resolved_note = :rn, "
                "version = version + 1, "
                "updated_at = now() WHERE critical_value_id = :id AND version = :ver"
            ),
            {
                "s": value.status,
                "ab": str(value.acknowledged_by) if value.acknowledged_by else None,
                "aa": value.acknowledged_at,
                "an": value.acknowledged_note,
                "rb": str(value.resolved_by) if value.resolved_by else None,
                "ra": value.resolved_at,
                "rn": value.resolved_note,
                "id": str(value.critical_value_id),
                "ver": expected_version,
            },
        )
        if cast(Any, res).rowcount == 0:
            raise ConflictError("critical value was modified concurrently; retry")
        return value

    def exists_for_result(self, lab_result_id: UUID, parameter_id: UUID) -> bool:
        row = self._session.execute(
            text(
                "SELECT 1 FROM ehospital.lab_critical_values "
                "WHERE lab_result_id = :rid AND parameter_id = :pid LIMIT 1"
            ),
            {"rid": str(lab_result_id), "pid": str(parameter_id)},
        ).fetchone()
        return row is not None
