"""PostgreSQL repository and verification gate for laboratory QC (Phase 3.6)."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError

from .qc_domain import QcRecord
from .qc_ports import QcRecordRepository, QcVerificationGate

_COLUMNS = (
    "qc_record_id, lab_test_id, hospital_id, branch_id, analyzer_code, control_lot, "
    "qc_date, expected_value, accepted_min, accepted_max, observed_value, status, "
    "resolution_note, resolved_by, resolved_at, override_reason, overridden_by, "
    "overridden_at, version"
)
_SELECT = f"SELECT {_COLUMNS} FROM ehospital.lab_qc_records"  # nosec B608 - static column list; bound params


class PgQcRecordRepository(QcRecordRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_record(row: Row[Any]) -> QcRecord:
        m = row._mapping
        return QcRecord(
            qc_record_id=UUID(str(m["qc_record_id"])),
            lab_test_id=UUID(str(m["lab_test_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            analyzer_code=str(m["analyzer_code"]),
            control_lot=str(m["control_lot"]),
            qc_date=m["qc_date"],
            expected_value=float(m["expected_value"]),
            accepted_min=float(m["accepted_min"]),
            accepted_max=float(m["accepted_max"]),
            observed_value=float(m["observed_value"]),
            status=str(m["status"]),
            resolution_note=m["resolution_note"],
            resolved_by=UUID(str(m["resolved_by"])) if m["resolved_by"] else None,
            resolved_at=m["resolved_at"],
            override_reason=m["override_reason"],
            overridden_by=UUID(str(m["overridden_by"])) if m["overridden_by"] else None,
            overridden_at=m["overridden_at"],
            version=int(m["version"]),
        )

    def add(self, record: QcRecord) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.lab_qc_records "
                "(qc_record_id, lab_test_id, hospital_id, branch_id, analyzer_code, "
                "control_lot, qc_date, expected_value, accepted_min, accepted_max, "
                "observed_value, status, version, created_at, updated_at) "
                "VALUES (:id, :tid, :h, :b, :ac, :lot, :date, :exp, :min, :max, "
                ":obs, :status, :ver, now(), now())"
            ),
            {
                "id": str(record.qc_record_id),
                "tid": str(record.lab_test_id),
                "h": str(record.hospital_id),
                "b": str(record.branch_id),
                "ac": record.analyzer_code,
                "lot": record.control_lot,
                "date": record.qc_date,
                "exp": record.expected_value,
                "min": record.accepted_min,
                "max": record.accepted_max,
                "obs": record.observed_value,
                "status": record.status,
                "ver": record.version,
            },
        )

    def get(self, qc_record_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> QcRecord | None:
        row = self._session.execute(
            text(f"{_SELECT} WHERE qc_record_id = :id AND hospital_id = :h AND branch_id = :b"),
            {"id": str(qc_record_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        return self._to_record(row) if row is not None else None

    def list_for_test(
        self, lab_test_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[QcRecord]:
        rows = self._session.execute(
            text(
                f"{_SELECT} WHERE lab_test_id = :tid "
                "AND hospital_id = :h AND branch_id = :b "
                "ORDER BY qc_date DESC, created_at DESC"
            ),
            {"tid": str(lab_test_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [self._to_record(r) for r in rows]

    def list_all(self, *, hospital_id: UUID, branch_id: UUID) -> list[QcRecord]:
        rows = self._session.execute(
            text(
                f"{_SELECT} WHERE hospital_id = :h AND branch_id = :b "
                "ORDER BY qc_date DESC, created_at DESC"
            ),
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [self._to_record(r) for r in rows]

    def update(self, record: QcRecord, *, expected_version: int) -> QcRecord:
        res = self._session.execute(
            text(
                "UPDATE ehospital.lab_qc_records SET status = :status, "
                "resolution_note = :rn, resolved_by = :rb, resolved_at = :ra, "
                "override_reason = :ovr, overridden_by = :ovrb, overridden_at = :ovra, "
                "version = version + 1, updated_at = now() "
                "WHERE qc_record_id = :id AND version = :ver"
            ),
            {
                "status": record.status,
                "rn": record.resolution_note,
                "rb": str(record.resolved_by) if record.resolved_by else None,
                "ra": record.resolved_at,
                "ovr": record.override_reason,
                "ovrb": str(record.overridden_by) if record.overridden_by else None,
                "ovra": record.overridden_at,
                "id": str(record.qc_record_id),
                "ver": expected_version,
            },
        )
        if cast(Any, res).rowcount == 0:
            raise ConflictError("QC record was modified concurrently; retry")
        return record


class PgQcVerificationGate(QcVerificationGate):
    """Blocks verification while any applicable QC run is out of range (LAB-010)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def assert_can_verify(
        self,
        lab_order_item_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
    ) -> None:
        row = self._session.execute(
            text(
                "SELECT q.qc_record_id, q.analyzer_code, q.qc_date "
                "FROM ehospital.lab_order_items oi "
                "JOIN ehospital.lab_qc_records q "
                "  ON q.lab_test_id = oi.lab_test_id "
                " AND q.hospital_id = :h AND q.branch_id = :b "
                "WHERE oi.lab_order_item_id = :oi "
                "  AND q.status = 'OUT_OF_RANGE' "
                "ORDER BY q.qc_date DESC LIMIT 1"
            ),
            {
                "oi": str(lab_order_item_id),
                "h": str(hospital_id),
                "b": str(branch_id),
            },
        ).fetchone()
        if row is not None:
            raise ConflictError(
                "out-of-range QC blocks result verification for this test "
                "until resolved or manager override with reason"
            )
