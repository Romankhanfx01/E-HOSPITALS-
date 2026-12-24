"""Application service for laboratory quality control (Phase 3.6)."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from ehospital.shared.errors import NotFoundError

from .qc_domain import QcRecord
from .qc_ports import QcRecordRepository


class RecordQcRun:
    def __init__(
        self,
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
    ) -> None:
        self.lab_test_id = lab_test_id
        self.hospital_id = hospital_id
        self.branch_id = branch_id
        self.analyzer_code = analyzer_code
        self.control_lot = control_lot
        self.qc_date = qc_date
        self.expected_value = expected_value
        self.accepted_min = accepted_min
        self.accepted_max = accepted_max
        self.observed_value = observed_value


class QcRecordService:
    def __init__(self, repo: QcRecordRepository) -> None:
        self._repo = repo

    def record(self, cmd: RecordQcRun) -> QcRecord:
        record = QcRecord.create(
            lab_test_id=cmd.lab_test_id,
            hospital_id=cmd.hospital_id,
            branch_id=cmd.branch_id,
            analyzer_code=cmd.analyzer_code,
            control_lot=cmd.control_lot,
            qc_date=cmd.qc_date,
            expected_value=cmd.expected_value,
            accepted_min=cmd.accepted_min,
            accepted_max=cmd.accepted_max,
            observed_value=cmd.observed_value,
        )
        self._repo.add(record)
        return record

    def get(
        self,
        qc_record_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
    ) -> QcRecord:
        record = self._repo.get(qc_record_id, hospital_id=hospital_id, branch_id=branch_id)
        if record is None:
            raise NotFoundError("QC record not found")
        return record

    def list_for_test(
        self, lab_test_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[QcRecord]:
        return self._repo.list_for_test(lab_test_id, hospital_id=hospital_id, branch_id=branch_id)

    def list_all(self, *, hospital_id: UUID, branch_id: UUID) -> list[QcRecord]:
        return self._repo.list_all(hospital_id=hospital_id, branch_id=branch_id)

    def resolve(
        self,
        qc_record_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        resolved_by: UUID,
        resolution_note: str,
    ) -> QcRecord:
        record = self.get(qc_record_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = record.resolve(
            version=version,
            resolved_by=resolved_by,
            resolution_note=resolution_note,
        )
        return self._repo.update(updated, expected_version=version)

    def override(
        self,
        qc_record_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        overridden_by: UUID,
        override_reason: str,
    ) -> QcRecord:
        record = self.get(qc_record_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = record.override(
            version=version,
            overridden_by=overridden_by,
            override_reason=override_reason,
        )
        return self._repo.update(updated, expected_version=version)
