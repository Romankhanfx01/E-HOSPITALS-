"""Laboratory results domain (Phase 3.4, LAB-001)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.shared.errors import ConflictError

_RESULT_STATUS = {"DRAFT", "ENTERED", "VERIFIED", "AMENDED", "CANCELLED"}


class ResultStatus(StrEnum):
    DRAFT = "DRAFT"
    ENTERED = "ENTERED"
    VERIFIED = "VERIFIED"
    AMENDED = "AMENDED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class LabResultItem:
    result_item_id: UUID
    lab_result_id: UUID
    parameter_id: UUID
    value_numeric: float | None
    value_text: str | None
    unit: str | None
    abnormal_flag: str | None
    comment: str | None

    @classmethod
    def create(
        cls,
        *,
        lab_result_id: UUID,
        parameter_id: UUID,
        value_numeric: float | None = None,
        value_text: str | None = None,
        unit: str | None = None,
        abnormal_flag: str | None = None,
        comment: str | None = None,
    ) -> LabResultItem:
        return cls(
            result_item_id=uuid4(),
            lab_result_id=lab_result_id,
            parameter_id=parameter_id,
            value_numeric=value_numeric,
            value_text=value_text,
            unit=unit,
            abnormal_flag=abnormal_flag,
            comment=comment,
        )


@dataclass(frozen=True, slots=True)
class LabResult:
    lab_result_id: UUID
    lab_order_item_id: UUID
    hospital_id: UUID
    branch_id: UUID
    version_no: int
    status: str
    entered_by: UUID | None
    verified_by: UUID | None
    entered_at: datetime
    verified_at: datetime | None
    version: int = 1
    items: list[LabResultItem] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        lab_order_item_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        entered_by: UUID | None,
        items: list[LabResultItem],
    ) -> LabResult:
        if not items:
            raise ValueError("at least one result item required")
        rid = uuid4()
        result_items = [
            LabResultItem(
                result_item_id=it.result_item_id or uuid4(),
                lab_result_id=rid,
                parameter_id=it.parameter_id,
                value_numeric=it.value_numeric,
                value_text=it.value_text,
                unit=it.unit,
                abnormal_flag=it.abnormal_flag,
                comment=it.comment,
            )
            for it in items
        ]
        return cls(
            lab_result_id=rid,
            lab_order_item_id=lab_order_item_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            version_no=1,
            status="DRAFT",
            entered_by=entered_by,
            verified_by=None,
            entered_at=datetime.now(),
            verified_at=None,
            version=1,
            items=result_items,
        )

    def enter(self, *, version: int) -> LabResult:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status not in ("DRAFT",):
            raise ValueError("only draft results can be entered")
        return LabResult(
            lab_result_id=self.lab_result_id,
            lab_order_item_id=self.lab_order_item_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            version_no=self.version_no,
            status="ENTERED",
            entered_by=self.entered_by,
            verified_by=self.verified_by,
            entered_at=self.entered_at,
            verified_at=self.verified_at,
            version=self.version + 1,
            items=self.items,
        )

    def verify(self, *, version: int, verified_by: UUID) -> LabResult:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status not in ("ENTERED",):
            raise ValueError("only entered results can be verified")
        return LabResult(
            lab_result_id=self.lab_result_id,
            lab_order_item_id=self.lab_order_item_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            version_no=self.version_no,
            status="VERIFIED",
            entered_by=self.entered_by,
            verified_by=verified_by,
            entered_at=self.entered_at,
            verified_at=datetime.now(),
            version=self.version + 1,
            items=self.items,
        )

    def amend(self, *, version: int, items: list[LabResultItem]) -> LabResult:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status not in ("VERIFIED", "AMENDED"):
            raise ValueError("only verified or amended results can be amended")
        return LabResult(
            lab_result_id=self.lab_result_id,
            lab_order_item_id=self.lab_order_item_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            version_no=self.version_no + 1,
            status="AMENDED",
            entered_by=self.entered_by,
            verified_by=None,
            entered_at=datetime.now(),
            verified_at=None,
            version=self.version + 1,
            items=items,
        )

    def cancel(self, *, version: int) -> LabResult:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status in ("CANCELLED",):
            raise ValueError("already cancelled")
        return LabResult(
            lab_result_id=self.lab_result_id,
            lab_order_item_id=self.lab_order_item_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            version_no=self.version_no,
            status="CANCELLED",
            entered_by=self.entered_by,
            verified_by=self.verified_by,
            entered_at=self.entered_at,
            verified_at=self.verified_at,
            version=self.version + 1,
            items=self.items,
        )
