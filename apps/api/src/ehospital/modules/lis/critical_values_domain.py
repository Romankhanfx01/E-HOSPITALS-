"""Laboratory critical values domain (Phase 3.5, LAB-001)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.shared.errors import ConflictError

_CRITICAL_STATUS = {"UNACKNOWLEDGED", "ACKNOWLEDGED", "RESOLVED"}


class CriticalStatus(StrEnum):
    UNACKNOWLEDGED = "UNACKNOWLEDGED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"


@dataclass(frozen=True, slots=True)
class LabCriticalValue:
    critical_value_id: UUID
    lab_result_id: UUID
    lab_order_item_id: UUID
    hospital_id: UUID
    branch_id: UUID
    parameter_id: UUID
    value_numeric: float | None
    value_text: str | None
    unit: str | None
    status: str
    acknowledged_by: UUID | None
    acknowledged_at: datetime | None
    acknowledged_note: str | None
    resolved_by: UUID | None
    resolved_at: datetime | None
    resolved_note: str | None
    version: int = 1

    @classmethod
    def create(
        cls,
        *,
        lab_result_id: UUID,
        lab_order_item_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        parameter_id: UUID,
        value_numeric: float | None = None,
        value_text: str | None = None,
        unit: str | None = None,
    ) -> LabCriticalValue:
        return cls(
            critical_value_id=uuid4(),
            lab_result_id=lab_result_id,
            lab_order_item_id=lab_order_item_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            parameter_id=parameter_id,
            value_numeric=value_numeric,
            value_text=value_text,
            unit=unit,
            status="UNACKNOWLEDGED",
            acknowledged_by=None,
            acknowledged_at=None,
            acknowledged_note=None,
            resolved_by=None,
            resolved_at=None,
            resolved_note=None,
            version=1,
        )

    def acknowledge(
        self,
        *,
        version: int,
        acknowledged_by: UUID,
        acknowledged_note: str | None = None,
    ) -> LabCriticalValue:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status != "UNACKNOWLEDGED":
            raise ValueError("only unacknowledged critical values can be acknowledged")
        return LabCriticalValue(
            critical_value_id=self.critical_value_id,
            lab_result_id=self.lab_result_id,
            lab_order_item_id=self.lab_order_item_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            parameter_id=self.parameter_id,
            value_numeric=self.value_numeric,
            value_text=self.value_text,
            unit=self.unit,
            status="ACKNOWLEDGED",
            acknowledged_by=acknowledged_by,
            acknowledged_at=datetime.now(UTC),
            acknowledged_note=acknowledged_note,
            resolved_by=self.resolved_by,
            resolved_at=self.resolved_at,
            resolved_note=self.resolved_note,
            version=self.version + 1,
        )

    def resolve(
        self,
        *,
        version: int,
        resolved_by: UUID,
        resolved_note: str | None = None,
    ) -> LabCriticalValue:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status != "ACKNOWLEDGED":
            raise ValueError("only acknowledged critical values can be resolved")
        return LabCriticalValue(
            critical_value_id=self.critical_value_id,
            lab_result_id=self.lab_result_id,
            lab_order_item_id=self.lab_order_item_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            parameter_id=self.parameter_id,
            value_numeric=self.value_numeric,
            value_text=self.value_text,
            unit=self.unit,
            status="RESOLVED",
            acknowledged_by=self.acknowledged_by,
            acknowledged_at=self.acknowledged_at,
            acknowledged_note=self.acknowledged_note,
            resolved_by=resolved_by,
            resolved_at=datetime.now(UTC),
            resolved_note=resolved_note,
            version=self.version + 1,
        )
