"""Laboratory quality-control domain (Phase 3.6, LAB-010)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.shared.errors import ConflictError


class QcStatus(StrEnum):
    IN_RANGE = "IN_RANGE"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    RESOLVED = "RESOLVED"
    OVERRIDDEN = "OVERRIDDEN"


@dataclass(frozen=True, slots=True)
class QcRecord:
    qc_record_id: UUID
    lab_test_id: UUID
    hospital_id: UUID
    branch_id: UUID
    analyzer_code: str
    control_lot: str
    qc_date: date
    expected_value: float
    accepted_min: float
    accepted_max: float
    observed_value: float
    status: str
    resolution_note: str | None
    resolved_by: UUID | None
    resolved_at: datetime | None
    override_reason: str | None
    overridden_by: UUID | None
    overridden_at: datetime | None
    version: int = 1

    @property
    def is_blocking(self) -> bool:
        return self.status == QcStatus.OUT_OF_RANGE

    @classmethod
    def create(
        cls,
        *,
        lab_test_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        analyzer_code: str,
        control_lot: str,
        qc_date: date,
        expected_value: float,
        accepted_min: float,
        accepted_max: float,
        observed_value: float,
    ) -> QcRecord:
        if not analyzer_code.strip() or not control_lot.strip():
            raise ValueError("analyzer_code and control_lot are required")
        if accepted_min > accepted_max:
            raise ValueError("accepted_min must not exceed accepted_max")
        status = (
            QcStatus.IN_RANGE
            if accepted_min <= observed_value <= accepted_max
            else QcStatus.OUT_OF_RANGE
        )
        return cls(
            qc_record_id=uuid4(),
            lab_test_id=lab_test_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            analyzer_code=analyzer_code.strip(),
            control_lot=control_lot.strip(),
            qc_date=qc_date,
            expected_value=expected_value,
            accepted_min=accepted_min,
            accepted_max=accepted_max,
            observed_value=observed_value,
            status=status,
            resolution_note=None,
            resolved_by=None,
            resolved_at=None,
            override_reason=None,
            overridden_by=None,
            overridden_at=None,
            version=1,
        )

    def resolve(self, *, version: int, resolved_by: UUID, resolution_note: str) -> QcRecord:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status != QcStatus.OUT_OF_RANGE:
            raise ValueError("only out-of-range QC records can be resolved")
        note = resolution_note.strip()
        if not note:
            raise ValueError("resolution_note is required")
        return QcRecord(
            qc_record_id=self.qc_record_id,
            lab_test_id=self.lab_test_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            analyzer_code=self.analyzer_code,
            control_lot=self.control_lot,
            qc_date=self.qc_date,
            expected_value=self.expected_value,
            accepted_min=self.accepted_min,
            accepted_max=self.accepted_max,
            observed_value=self.observed_value,
            status=QcStatus.RESOLVED,
            resolution_note=note,
            resolved_by=resolved_by,
            resolved_at=datetime.now(UTC),
            override_reason=None,
            overridden_by=None,
            overridden_at=None,
            version=self.version + 1,
        )

    def override(self, *, version: int, overridden_by: UUID, override_reason: str) -> QcRecord:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status != QcStatus.OUT_OF_RANGE:
            raise ValueError("only out-of-range QC records can be overridden")
        reason = override_reason.strip()
        if not reason:
            raise ValueError("override_reason is required")
        return QcRecord(
            qc_record_id=self.qc_record_id,
            lab_test_id=self.lab_test_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            analyzer_code=self.analyzer_code,
            control_lot=self.control_lot,
            qc_date=self.qc_date,
            expected_value=self.expected_value,
            accepted_min=self.accepted_min,
            accepted_max=self.accepted_max,
            observed_value=self.observed_value,
            status=QcStatus.OVERRIDDEN,
            resolution_note=None,
            resolved_by=None,
            resolved_at=None,
            override_reason=reason,
            overridden_by=overridden_by,
            overridden_at=datetime.now(UTC),
            version=self.version + 1,
        )
