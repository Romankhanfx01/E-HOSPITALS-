"""Repository and verification-gate ports for laboratory QC (Phase 3.6)."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .qc_domain import QcRecord


class QcRecordRepository(Protocol):
    def add(self, record: QcRecord) -> None: ...
    def get(
        self,
        qc_record_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
    ) -> QcRecord | None: ...
    def list_for_test(
        self, lab_test_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[QcRecord]: ...
    def list_all(self, *, hospital_id: UUID, branch_id: UUID) -> list[QcRecord]: ...
    def update(self, record: QcRecord, *, expected_version: int) -> QcRecord: ...


class QcVerificationGate(Protocol):
    """Blocks result verification while a test has out-of-range QC (LAB-010)."""

    def assert_can_verify(
        self,
        lab_order_item_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
    ) -> None: ...
