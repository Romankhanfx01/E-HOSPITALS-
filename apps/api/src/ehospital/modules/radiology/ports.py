"""Radiology repository protocol."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID


class RadiologyRepository(Protocol):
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
    ) -> dict[str, Any]: ...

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
    ) -> tuple[list[dict[str, Any]], int]: ...

    def get_record(self, radiology_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None: ...

    def update_report(
        self,
        radiology_id: UUID,
        *,
        hospital_id: UUID,
        report_text: str,
        expected_version: int,
        updated_by: UUID,
    ) -> dict[str, Any]: ...

    def mark_refunded(
        self,
        radiology_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        updated_by: UUID,
    ) -> dict[str, Any]: ...

    def soft_delete(
        self,
        radiology_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        deleted_by: UUID,
    ) -> dict[str, Any]: ...
