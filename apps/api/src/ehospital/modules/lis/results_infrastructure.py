"""PostgreSQL repository for laboratory results (Phase 3.4)."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError

from .results_domain import LabResult, LabResultItem
from .results_ports import LabResultRepository


class PgLabResultRepository(LabResultRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_item(row: Row[Any]) -> LabResultItem:
        m = row._mapping
        return LabResultItem(
            result_item_id=UUID(str(m["result_item_id"])),
            lab_result_id=UUID(str(m["lab_result_id"])),
            parameter_id=UUID(str(m["parameter_id"])),
            value_numeric=m["value_numeric"],
            value_text=m["value_text"],
            unit=m["unit"],
            abnormal_flag=m["abnormal_flag"],
            comment=m["comment"],
        )

    @staticmethod
    def _to_result(row: Row[Any], items: list[LabResultItem]) -> LabResult:
        m = row._mapping
        return LabResult(
            lab_result_id=UUID(str(m["lab_result_id"])),
            lab_order_item_id=UUID(str(m["lab_order_item_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            version_no=int(m["version_no"]),
            status=str(m["status"]),
            entered_by=UUID(str(m["entered_by"])) if m["entered_by"] else None,
            verified_by=UUID(str(m["verified_by"])) if m["verified_by"] else None,
            entered_at=m["entered_at"],
            verified_at=m["verified_at"],
            version=int(m["version"]),
            items=items,
        )

    def add(self, result: LabResult) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.lab_results "
                "(lab_result_id, lab_order_item_id, hospital_id, branch_id, "
                "version_no, status, entered_by, verified_by, entered_at, "
                "verified_at, version, created_at, updated_at) "
                "VALUES (:id, :oi, :h, :b, :vn, :s, :eb, :vb, :ea, :va, :ver, now(), now())"
            ),
            {
                "id": str(result.lab_result_id),
                "oi": str(result.lab_order_item_id),
                "h": str(result.hospital_id),
                "b": str(result.branch_id),
                "vn": result.version_no,
                "s": result.status,
                "eb": str(result.entered_by) if result.entered_by else None,
                "vb": str(result.verified_by) if result.verified_by else None,
                "ea": result.entered_at,
                "va": result.verified_at,
                "ver": result.version,
            },
        )
        for it in result.items:
            self._session.execute(
                text(
                    "INSERT INTO ehospital.lab_result_items "
                    "(result_item_id, lab_result_id, parameter_id, value_numeric, "
                    "value_text, unit, abnormal_flag, comment, version, created_at, updated_at) "
                    "VALUES (:rid, :lid, :pid, :vn, :vt, :u, :af, :c, :ver, now(), now())"
                ),
                {
                    "rid": str(it.result_item_id),
                    "lid": str(result.lab_result_id),
                    "pid": str(it.parameter_id),
                    "vn": it.value_numeric,
                    "vt": it.value_text,
                    "u": it.unit,
                    "af": it.abnormal_flag,
                    "c": it.comment,
                    "ver": 1,
                },
            )

    def get(self, result_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabResult | None:
        row = self._session.execute(
            text(
                "SELECT lab_result_id, lab_order_item_id, hospital_id, branch_id, "
                "version_no, status, entered_by, verified_by, entered_at, "
                "verified_at, version "
                "FROM ehospital.lab_results "
                "WHERE lab_result_id = :id AND hospital_id = :h AND branch_id = :b"
            ),
            {"id": str(result_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        if row is None:
            return None
        item_rows = self._session.execute(
            text(
                "SELECT result_item_id, lab_result_id, parameter_id, value_numeric, "
                "value_text, unit, abnormal_flag, comment "
                "FROM ehospital.lab_result_items WHERE lab_result_id = :lid"
            ),
            {"lid": str(result_id)},
        ).fetchall()
        items = [self._to_item(r) for r in item_rows]
        return self._to_result(row, items)

    def list_for_order_item(self, order_item_id: UUID) -> list[LabResult]:
        rows = self._session.execute(
            text(
                "SELECT lab_result_id, lab_order_item_id, hospital_id, branch_id, "
                "version_no, status, entered_by, verified_by, entered_at, "
                "verified_at, version "
                "FROM ehospital.lab_results "
                "WHERE lab_order_item_id = :oi ORDER BY version_no DESC, entered_at DESC"
            ),
            {"oi": str(order_item_id)},
        ).fetchall()
        result: list[LabResult] = []
        for row in rows:
            rid = UUID(str(row._mapping["lab_result_id"]))
            item_rows = self._session.execute(
                text(
                    "SELECT result_item_id, lab_result_id, parameter_id, value_numeric, "
                    "value_text, unit, abnormal_flag, comment "
                    "FROM ehospital.lab_result_items WHERE lab_result_id = :lid"
                ),
                {"lid": str(rid)},
            ).fetchall()
            items = [self._to_item(r) for r in item_rows]
            result.append(self._to_result(row, items))
        return result

    def update(self, result: LabResult, *, expected_version: int) -> LabResult:
        res = self._session.execute(
            text(
                "UPDATE ehospital.lab_results SET status = :s, entered_by = :eb, "
                "verified_by = :vb, verified_at = :va, version = version + 1, "
                "updated_at = now() WHERE lab_result_id = :id AND version = :ver"
            ),
            {
                "s": result.status,
                "eb": str(result.entered_by) if result.entered_by else None,
                "vb": str(result.verified_by) if result.verified_by else None,
                "va": result.verified_at,
                "id": str(result.lab_result_id),
                "ver": expected_version,
            },
        )
        if cast(Any, res).rowcount == 0:
            raise ConflictError("result was modified concurrently; retry")
        # Replace result items: delete old, insert new
        self._session.execute(
            text("DELETE FROM ehospital.lab_result_items WHERE lab_result_id = :lid"),
            {"lid": str(result.lab_result_id)},
        )
        for it in result.items:
            self._session.execute(
                text(
                    "INSERT INTO ehospital.lab_result_items "
                    "(result_item_id, lab_result_id, parameter_id, value_numeric, "
                    "value_text, unit, abnormal_flag, comment, version, created_at, updated_at) "
                    "VALUES (:rid, :lid, :pid, :vn, :vt, :u, :af, :c, :ver, now(), now())"
                ),
                {
                    "rid": str(it.result_item_id),
                    "lid": str(result.lab_result_id),
                    "pid": str(it.parameter_id),
                    "vn": it.value_numeric,
                    "vt": it.value_text,
                    "u": it.unit,
                    "af": it.abnormal_flag,
                    "c": it.comment,
                    "ver": 1,
                },
            )
        return result
