"""Laboratory results domain (Phase 3.4, LAB-001, LAB-004, LAB-005, LAB-006, LAB-008)."""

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


def classify_abnormal_flag(
    value_numeric: float | None, low: float | None, high: float | None
) -> str | None:
    """Automatic H/L flagging against an effective reference range."""
    if value_numeric is None or (low is None and high is None):
        return None
    if low is not None and value_numeric < low:
        return "L"
    if high is not None and value_numeric > high:
        return "H"
    return "NORMAL"


def is_critical_breach(
    value_numeric: float | None, critical_low: float | None, critical_high: float | None
) -> bool:
    if value_numeric is None:
        return False
    return (critical_low is not None and value_numeric <= critical_low) or (
        critical_high is not None and value_numeric >= critical_high
    )


def format_reference_range(
    low: float | None, high: float | None, text: str | None = None
) -> str | None:
    if text:
        return text
    if low is not None and high is not None:
        return f"{low:g} - {high:g}"
    if low is not None:
        return f">= {low:g}"
    if high is not None:
        return f"<= {high:g}"
    return None


@dataclass(frozen=True, slots=True)
class ResultContext:
    reference_range_id: UUID | None = None
    reference_range_low: float | None = None
    reference_range_high: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None
    reference_range_text: str | None = None
    delta_flag: str | None = None
    delta_previous_value: float | None = None
    delta_previous_result_id: UUID | None = None
    abnormal_flag: str | None = None
    ordering_doctor_id: UUID | None = None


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
    reference_range_id: UUID | None = None
    reference_range_low: float | None = None
    reference_range_high: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None
    reference_range_text: str | None = None
    delta_flag: str | None = None
    delta_previous_value: float | None = None
    delta_previous_result_id: UUID | None = None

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

    @property
    def reference_range_display(self) -> str | None:
        return format_reference_range(
            self.reference_range_low, self.reference_range_high, self.reference_range_text
        )

    def with_context(self, ctx: ResultContext) -> LabResultItem:
        auto_flag = classify_abnormal_flag(
            self.value_numeric, ctx.reference_range_low, ctx.reference_range_high
        )
        return LabResultItem(
            result_item_id=self.result_item_id,
            lab_result_id=self.lab_result_id,
            parameter_id=self.parameter_id,
            value_numeric=self.value_numeric,
            value_text=self.value_text,
            unit=self.unit,
            abnormal_flag=auto_flag or self.abnormal_flag,
            comment=self.comment,
            reference_range_id=ctx.reference_range_id,
            reference_range_low=ctx.reference_range_low,
            reference_range_high=ctx.reference_range_high,
            critical_low=ctx.critical_low,
            critical_high=ctx.critical_high,
            reference_range_text=format_reference_range(
                ctx.reference_range_low, ctx.reference_range_high, ctx.reference_range_text
            ),
            delta_flag=ctx.delta_flag,
            delta_previous_value=ctx.delta_previous_value,
            delta_previous_result_id=ctx.delta_previous_result_id,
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
    amendment_reason: str | None = None
    amended_from_result_id: UUID | None = None
    ordering_doctor_id: UUID | None = None
    published_at: datetime | None = None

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
                reference_range_id=it.reference_range_id,
                reference_range_low=it.reference_range_low,
                reference_range_high=it.reference_range_high,
                critical_low=it.critical_low,
                critical_high=it.critical_high,
                reference_range_text=it.reference_range_text,
                delta_flag=it.delta_flag,
                delta_previous_value=it.delta_previous_value,
                delta_previous_result_id=it.delta_previous_result_id,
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
            amendment_reason=self.amendment_reason,
            amended_from_result_id=self.amended_from_result_id,
            ordering_doctor_id=self.ordering_doctor_id,
            published_at=self.published_at,
        )

    def verify(
        self, *, version: int, verified_by: UUID, items: list[LabResultItem] | None = None
    ) -> LabResult:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status not in ("ENTERED",):
            raise ValueError("only entered results can be verified")
        now = datetime.now()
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
            verified_at=now,
            version=self.version + 1,
            items=items if items is not None else self.items,
            amendment_reason=self.amendment_reason,
            amended_from_result_id=self.amended_from_result_id,
            ordering_doctor_id=self.ordering_doctor_id,
            published_at=now,
        )

    def amend(
        self,
        *,
        version: int,
        items: list[LabResultItem],
        actor_id: UUID,
        amendment_reason: str,
    ) -> LabResult:
        """Create a new immutable, verified amendment; never mutate the original row."""
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status not in ("VERIFIED", "AMENDED"):
            raise ValueError("only verified or amended results can be amended")
        reason = amendment_reason.strip()
        if not reason:
            raise ValueError("amendment_reason is required")
        if not items:
            raise ValueError("at least one result item required")
        rid = uuid4()
        now = datetime.now()
        amended_items = [
            LabResultItem(
                result_item_id=it.result_item_id or uuid4(),
                lab_result_id=rid,
                parameter_id=it.parameter_id,
                value_numeric=it.value_numeric,
                value_text=it.value_text,
                unit=it.unit,
                abnormal_flag=it.abnormal_flag,
                comment=it.comment,
                reference_range_id=it.reference_range_id,
                reference_range_low=it.reference_range_low,
                reference_range_high=it.reference_range_high,
                critical_low=it.critical_low,
                critical_high=it.critical_high,
                reference_range_text=it.reference_range_text,
                delta_flag=it.delta_flag,
                delta_previous_value=it.delta_previous_value,
                delta_previous_result_id=it.delta_previous_result_id,
            )
            for it in items
        ]
        return LabResult(
            lab_result_id=rid,
            lab_order_item_id=self.lab_order_item_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            version_no=self.version_no + 1,
            status="AMENDED",
            entered_by=actor_id,
            verified_by=actor_id,
            entered_at=now,
            verified_at=now,
            version=1,
            items=amended_items,
            amendment_reason=reason,
            amended_from_result_id=self.lab_result_id,
            ordering_doctor_id=self.ordering_doctor_id,
            published_at=now,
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
            amendment_reason=self.amendment_reason,
            amended_from_result_id=self.amended_from_result_id,
            ordering_doctor_id=self.ordering_doctor_id,
            published_at=self.published_at,
        )
