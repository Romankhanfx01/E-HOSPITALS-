"""PostgreSQL repository for laboratory samples (Phase 3.3, LAB-001)."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from .samples_domain import LabSample
from .samples_ports import LabSampleRepository


class PgLabSampleRepository(LabSampleRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, sample: LabSample) -> LabSample:
        self._session.execute(
            text(
                "INSERT INTO ehospital.lab_samples "
                "(sample_id, lab_order_item_id, barcode, specimen_type, status, "
                "collected_at, received_at, rejected_at, rejection_reason, version) "
                "VALUES (:id, :oi, :bc, :st, :s, :ca, :ra, :rj, :rr, :v)"
            ),
            {
                "id": str(sample.sample_id),
                "oi": str(sample.lab_order_item_id),
                "bc": sample.barcode,
                "st": sample.specimen_type,
                "s": sample.status,
                "ca": sample.collected_at,
                "ra": sample.received_at,
                "rj": sample.rejected_at,
                "rr": sample.rejection_reason,
                "v": sample.version,
            },
        )
        return sample

    def get(self, sample_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabSample | None:
        row = self._session.execute(
            text(
                "SELECT s.sample_id, s.lab_order_item_id, s.barcode, s.specimen_type, s.status, "
                "s.collected_at, s.received_at, s.rejected_at, s.rejection_reason, s.version "
                "FROM ehospital.lab_samples s "
                "JOIN ehospital.lab_order_items i ON i.lab_order_item_id = s.lab_order_item_id "
                "JOIN ehospital.lab_orders o ON o.lab_order_id = i.lab_order_id "
                "WHERE s.sample_id = :id AND o.hospital_id = :h AND o.branch_id = :b"
            ),
            {"id": str(sample_id), "h": str(hospital_id), "b": str(branch_id)},
        ).first()
        return self._to_sample(row) if row else None

    def get_by_barcode(self, barcode: str) -> LabSample | None:
        row = self._session.execute(
            text(
                "SELECT sample_id, lab_order_item_id, barcode, specimen_type, status, "
                "collected_at, received_at, rejected_at, rejection_reason, version "
                "FROM ehospital.lab_samples WHERE barcode = :bc"
            ),
            {"bc": barcode},
        ).first()
        return self._to_sample(row) if row else None

    def list_for_order_item(self, order_item_id: UUID) -> list[LabSample]:
        rows = self._session.execute(
            text(
                "SELECT sample_id, lab_order_item_id, barcode, specimen_type, status, "
                "collected_at, received_at, rejected_at, rejection_reason, version "
                "FROM ehospital.lab_samples "
                "WHERE lab_order_item_id = :oi ORDER BY collected_at DESC"
            ),
            {"oi": str(order_item_id)},
        ).fetchall()
        return [self._to_sample(r) for r in rows]

    def update(self, sample: LabSample, *, expected_version: int) -> LabSample:
        res = self._session.execute(
            text(
                "UPDATE ehospital.lab_samples SET status = :s, received_at = :ra, "
                "rejected_at = :rj, rejection_reason = :rr, version = version + 1, "
                "updated_at = now() WHERE sample_id = :id AND version = :ver"
            ),
            {
                "s": sample.status,
                "ra": sample.received_at,
                "rj": sample.rejected_at,
                "rr": sample.rejection_reason,
                "id": str(sample.sample_id),
                "ver": expected_version,
            },
        )
        if cast(Any, res).rowcount == 0:
            from ehospital.shared.errors import ConflictError

            raise ConflictError("sample was modified concurrently; retry")
        return sample

    @staticmethod
    def _to_sample(row: Any) -> LabSample:
        m = row._mapping
        from uuid import UUID as _U

        return LabSample(
            sample_id=_U(str(m["sample_id"])),
            lab_order_item_id=_U(str(m["lab_order_item_id"])),
            barcode=str(m["barcode"]),
            specimen_type=str(m["specimen_type"]),
            status=str(m["status"]),
            collected_at=m["collected_at"],
            received_at=m["received_at"],
            rejected_at=m["rejected_at"],
            rejection_reason=m["rejection_reason"],
            version=int(m["version"]),
        )
