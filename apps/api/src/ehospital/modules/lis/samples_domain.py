"""Laboratory samples domain (Phase 3.3, LAB-001)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.shared.errors import ConflictError

_SAMPLE_STATUS = {"COLLECTED", "RECEIVED", "REJECTED", "RECOLLECTED"}


class SampleStatus(StrEnum):
    COLLECTED = "COLLECTED"
    RECEIVED = "RECEIVED"
    REJECTED = "REJECTED"
    RECOLLECTED = "RECOLLECTED"


@dataclass(frozen=True, slots=True)
class LabSample:
    sample_id: UUID
    lab_order_item_id: UUID
    barcode: str
    specimen_type: str
    status: str
    collected_at: datetime | None
    received_at: datetime | None
    rejected_at: datetime | None
    rejection_reason: str | None
    version: int = 1

    @classmethod
    def create(
        cls,
        *,
        lab_order_item_id: UUID,
        barcode: str,
        specimen_type: str,
    ) -> LabSample:
        if not barcode.strip():
            raise ValueError("barcode required")
        if not specimen_type.strip():
            raise ValueError("specimen_type required")
        return cls(
            sample_id=uuid4(),
            lab_order_item_id=lab_order_item_id,
            barcode=barcode.strip(),
            specimen_type=specimen_type.strip(),
            status="COLLECTED",
            collected_at=datetime.now(),
            received_at=None,
            rejected_at=None,
            rejection_reason=None,
            version=1,
        )

    def receive(self, *, version: int) -> LabSample:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status not in ("COLLECTED", "RECOLLECTED"):
            raise ValueError("cannot receive sample in current status")
        return LabSample(
            sample_id=self.sample_id,
            lab_order_item_id=self.lab_order_item_id,
            barcode=self.barcode,
            specimen_type=self.specimen_type,
            status="RECEIVED",
            collected_at=self.collected_at,
            received_at=datetime.now(),
            rejected_at=self.rejected_at,
            rejection_reason=self.rejection_reason,
            version=self.version + 1,
        )

    def reject(self, *, version: int, reason: str) -> LabSample:
        if version != self.version:
            raise ConflictError("version mismatch")
        if not reason.strip():
            raise ValueError("rejection reason required")
        return LabSample(
            sample_id=self.sample_id,
            lab_order_item_id=self.lab_order_item_id,
            barcode=self.barcode,
            specimen_type=self.specimen_type,
            status="REJECTED",
            collected_at=self.collected_at,
            received_at=self.received_at,
            rejected_at=datetime.now(),
            rejection_reason=reason.strip(),
            version=self.version + 1,
        )

    def recollect(self, *, version: int, new_barcode: str) -> LabSample:
        if version != self.version:
            raise ConflictError("version mismatch")
        if self.status != "REJECTED":
            raise ValueError("only rejected samples can be recollected")
        if not new_barcode.strip():
            raise ValueError("barcode required")
        return LabSample(
            sample_id=uuid4(),
            lab_order_item_id=self.lab_order_item_id,
            barcode=new_barcode.strip(),
            specimen_type=self.specimen_type,
            status="RECOLLECTED",
            collected_at=datetime.now(),
            received_at=None,
            rejected_at=None,
            rejection_reason=None,
            version=1,
        )
