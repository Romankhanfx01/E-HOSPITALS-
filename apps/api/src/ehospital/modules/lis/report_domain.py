"""Laboratory report domain (Phase 3.4/3.5, LAB-006, LAB-008, LAB-009)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from ehospital.shared.errors import ConflictError


@dataclass(frozen=True, slots=True)
class LabReport:
    lab_report_id: UUID
    report_no: str
    lab_result_id: UUID
    lab_order_item_id: UUID
    lab_order_id: UUID
    hospital_id: UUID
    branch_id: UUID
    patient_id: UUID
    sample_id: UUID | None
    verified_by: UUID
    verified_at: datetime
    collected_at: datetime | None
    reported_at: datetime
    is_amended: bool
    amendment_reason: str | None
    supersedes_report_id: UUID | None
    authenticity_code: str
    version: int = 1

    @classmethod
    def create(
        cls,
        *,
        report_no: str,
        lab_result_id: UUID,
        lab_order_item_id: UUID,
        lab_order_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID,
        sample_id: UUID | None,
        verified_by: UUID,
        verified_at: datetime,
        collected_at: datetime | None,
        is_amended: bool,
        amendment_reason: str | None,
        supersedes_report_id: UUID | None,
        authenticity_code: str,
    ) -> LabReport:
        if is_amended and not (amendment_reason and amendment_reason.strip()):
            raise ConflictError("amended reports require an amendment reason")
        return cls(
            lab_report_id=uuid4(),
            report_no=report_no,
            lab_result_id=lab_result_id,
            lab_order_item_id=lab_order_item_id,
            lab_order_id=lab_order_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            sample_id=sample_id,
            verified_by=verified_by,
            verified_at=verified_at,
            collected_at=collected_at,
            reported_at=datetime.now(UTC),
            is_amended=is_amended,
            amendment_reason=amendment_reason,
            supersedes_report_id=supersedes_report_id,
            authenticity_code=authenticity_code,
            version=1,
        )


@dataclass(frozen=True, slots=True)
class ReportOrderContext:
    lab_order_id: UUID
    patient_id: UUID
    sample_id: UUID | None
    collected_at: datetime | None


@dataclass(frozen=True, slots=True)
class ReportMetadata:
    hospital_name: str
    hospital_code: str
    branch_name: str
    patient_name: str
    mrn: str
    order_ref: str
    sample_barcode: str | None
    verifier_name: str
    parameter_names: dict[UUID, str]
    verification_base_url: str
