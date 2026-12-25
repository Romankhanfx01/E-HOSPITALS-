"""PostgreSQL repository for Phase 5 Radiology.

All writes are tenant-scoped, version-checked (optimistic locking) and soft-only.
"""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError, NotFoundError

from .domain import validate_status, validate_test_type


def _row_dict(row: Row[Any]) -> dict[str, Any]:
    return cast(dict[str, Any], dict(row._mapping))


class PgRadiologyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _require_row(self, row: Row[Any] | None, radiology_id: UUID, hospital_id: UUID) -> Row[Any]:
        if row is not None:
            return row
        if self.get_record(radiology_id, hospital_id=hospital_id) is None:
            raise NotFoundError("radiology record not found")
        raise ConflictError("radiology record is in an invalid state or version is stale")

    def create_record(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID,
        doctor_id: UUID | None,
        test_type: str,
        test_name: str,
        created_by: UUID,
    ) -> dict[str, Any]:
        validate_test_type(test_type)
        patient = self._session.execute(
            text("SELECT 1 FROM ehospital.patients WHERE patient_id = :p AND hospital_id = :h"),
            {"p": str(patient_id), "h": str(hospital_id)},
        ).fetchone()
        if patient is None:
            raise NotFoundError("patient not found in hospital scope")
        if doctor_id is not None:
            doctor = self._session.execute(
                text("SELECT 1 FROM ehospital.doctors WHERE doctor_id = :d AND hospital_id = :h"),
                {"d": str(doctor_id), "h": str(hospital_id)},
            ).fetchone()
            if doctor is None:
                raise NotFoundError("doctor not found in hospital scope")
        row = self._session.execute(
            text(
                """
                INSERT INTO ehospital.radiology_records
                    (hospital_id, branch_id, patient_id, doctor_id,
                     test_type, test_name, created_by)
                VALUES (:h, :b, :p, :d, :tt, :tn, :cb)
                RETURNING *
                """
            ),
            {
                "h": str(hospital_id),
                "b": str(branch_id),
                "p": str(patient_id),
                "d": str(doctor_id) if doctor_id else None,
                "tt": test_type,
                "tn": test_name,
                "cb": str(created_by),
            },
        ).fetchone()
        if row is None:
            raise ConflictError("radiology record creation failed")
        return _row_dict(row)

    @staticmethod
    def _filters(
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        patient_id: UUID | None = None,
        search: str | None = None,
        status: str | None = None,
    ) -> tuple[str, dict[str, Any]]:
        # Filter fragments are fixed literals; all values are bound parameters.
        filters = ["r.hospital_id = :h", "r.deleted_at IS NULL"]
        params: dict[str, Any] = {"h": str(hospital_id)}
        if branch_id:
            filters.append("r.branch_id = :b")
            params["b"] = str(branch_id)
        if patient_id:
            filters.append("r.patient_id = :p")
            params["p"] = str(patient_id)
        if status:
            validate_status(status)
            filters.append("r.status = :s")
            params["s"] = status
        if search:
            # EXISTS avoids duplicate rows when a patient has multiple MRNs.
            filters.append(
                "(r.test_name ILIKE :q OR r.report_text ILIKE :q "
                "OR EXISTS (SELECT 1 FROM ehospital.patients p "
                "WHERE p.patient_id = r.patient_id AND p.full_name ILIKE :q) "
                "OR EXISTS (SELECT 1 FROM ehospital.patient_identifiers pi "
                "WHERE pi.patient_id = r.patient_id AND pi.mrn ILIKE :q))"
            )
            params["q"] = f"%{search}%"
        return " AND ".join(filters), params

    def count_records(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        patient_id: UUID | None = None,
        search: str | None = None,
        status: str | None = None,
    ) -> int:
        where, params = self._filters(
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            search=search,
            status=status,
        )
        row = self._session.execute(
            text(
                f"SELECT count(*) FROM ehospital.radiology_records r WHERE {where}"  # nosec B608
            ),
            params,
        ).fetchone()
        return int(row[0]) if row is not None else 0

    def list_records(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        patient_id: UUID | None = None,
        search: str | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        where, params = self._filters(
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            search=search,
            status=status,
        )
        total = self.count_records(
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            search=search,
            status=status,
        )
        rows = self._session.execute(
            text(
                f"SELECT r.* FROM ehospital.radiology_records r "
                f"WHERE {where} "
                f"ORDER BY r.created_at DESC, r.radiology_id DESC "  # nosec B608
                f"OFFSET :off LIMIT :lim"
            ),
            {**params, "off": offset, "lim": limit},
        ).fetchall()
        return [_row_dict(r) for r in rows], total

    def get_record(self, radiology_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        row = self._session.execute(
            text(
                "SELECT * FROM ehospital.radiology_records "
                "WHERE radiology_id = :id AND hospital_id = :h AND deleted_at IS NULL"
            ),
            {"id": str(radiology_id), "h": str(hospital_id)},
        ).fetchone()
        return _row_dict(row) if row else None

    def update_report(
        self,
        radiology_id: UUID,
        *,
        hospital_id: UUID,
        report_text: str,
        expected_version: int,
        updated_by: UUID,
    ) -> dict[str, Any]:
        row = self._session.execute(
            text(
                """
                UPDATE ehospital.radiology_records
                SET report_text = :rt, status = 'REPORTED', updated_by = :ub,
                    version = version + 1, updated_at = now()
                WHERE radiology_id = :id AND hospital_id = :h
                  AND deleted_at IS NULL AND status = 'PENDING' AND version = :v
                RETURNING *
                """
            ),
            {
                "rt": report_text,
                "ub": str(updated_by),
                "id": str(radiology_id),
                "h": str(hospital_id),
                "v": expected_version,
            },
        ).fetchone()
        return _row_dict(self._require_row(row, radiology_id, hospital_id))

    def mark_refunded(
        self,
        radiology_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        updated_by: UUID,
    ) -> dict[str, Any]:
        row = self._session.execute(
            text(
                """
                UPDATE ehospital.radiology_records
                SET status = 'REFUNDED', updated_by = :ub,
                    version = version + 1, updated_at = now()
                WHERE radiology_id = :id AND hospital_id = :h
                  AND deleted_at IS NULL AND status IN ('PENDING', 'REPORTED') AND version = :v
                RETURNING *
                """
            ),
            {
                "ub": str(updated_by),
                "id": str(radiology_id),
                "h": str(hospital_id),
                "v": expected_version,
            },
        ).fetchone()
        return _row_dict(self._require_row(row, radiology_id, hospital_id))

    def soft_delete(
        self,
        radiology_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        deleted_by: UUID,
    ) -> dict[str, Any]:
        row = self._session.execute(
            text(
                """
                UPDATE ehospital.radiology_records
                SET deleted_at = now(), deleted_by = :db, version = version + 1, updated_at = now()
                WHERE radiology_id = :id AND hospital_id = :h
                  AND deleted_at IS NULL AND version = :v
                RETURNING *
                """
            ),
            {
                "db": str(deleted_by),
                "id": str(radiology_id),
                "h": str(hospital_id),
                "v": expected_version,
            },
        ).fetchone()
        return _row_dict(self._require_row(row, radiology_id, hospital_id))
