"""Application service for laboratory PDF reports (LAB-006, LAB-008, LAB-009)."""

from __future__ import annotations

import hashlib
import hmac
from uuid import UUID, uuid4

from ehospital.shared.errors import NotFoundError

from .report_domain import LabReport, ReportMetadata
from .report_ports import (
    LabReportRepository,
    ReportMetadataProvider,
    ReportPdfRenderer,
)
from .results_domain import LabResult, LabResultItem


class LabReportService:
    def __init__(
        self,
        *,
        repo: LabReportRepository,
        metadata: ReportMetadataProvider,
        renderer: ReportPdfRenderer,
        secret_key: str,
    ) -> None:
        self._repo = repo
        self._metadata = metadata
        self._renderer = renderer
        self._secret_key = secret_key

    def create_for_result(
        self, result: LabResult, *, supersedes_report_id: UUID | None = None
    ) -> LabReport:
        if (
            result.status not in ("VERIFIED", "AMENDED")
            or result.verified_by is None
            or result.verified_at is None
        ):
            raise ValueError("only verified or amended results can produce reports")
        ctx = self._metadata.order_context(result.lab_order_item_id)
        report_no = f"RPT-{uuid4().hex[:12].upper()}"
        authenticity_code = (
            hmac.new(
                self._secret_key.encode("utf-8"),
                f"{report_no}:{result.lab_result_id}".encode(),
                hashlib.sha256,
            )
            .hexdigest()[:32]
            .upper()
        )
        report = LabReport.create(
            report_no=report_no,
            lab_result_id=result.lab_result_id,
            lab_order_item_id=result.lab_order_item_id,
            lab_order_id=ctx.lab_order_id,
            hospital_id=result.hospital_id,
            branch_id=result.branch_id,
            patient_id=ctx.patient_id,
            sample_id=ctx.sample_id,
            verified_by=result.verified_by,
            verified_at=result.verified_at,
            collected_at=ctx.collected_at,
            is_amended=result.status == "AMENDED",
            amendment_reason=result.amendment_reason,
            supersedes_report_id=supersedes_report_id,
            authenticity_code=authenticity_code,
        )
        self._repo.add(report)
        return report

    def get(self, report_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabReport:
        report = self._repo.get(report_id, hospital_id=hospital_id, branch_id=branch_id)
        if report is None:
            raise NotFoundError("lab report not found")
        return report

    def list_for_result(
        self, lab_result_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[LabReport]:
        return self._repo.list_for_result(
            lab_result_id, hospital_id=hospital_id, branch_id=branch_id
        )

    def list_for_hospital(self, *, hospital_id: UUID, branch_id: UUID) -> list[LabReport]:
        return self._repo.list_for_hospital(hospital_id=hospital_id, branch_id=branch_id)

    def latest_for_order_item(self, lab_order_item_id: UUID) -> LabReport | None:
        return self._repo.latest_for_order_item(lab_order_item_id)

    def find_by_authenticity_code(
        self, code: str, *, hospital_id: UUID, branch_id: UUID
    ) -> LabReport:
        report = self._repo.find_by_authenticity_code(
            code, hospital_id=hospital_id, branch_id=branch_id
        )
        if report is None:
            raise NotFoundError("lab report not found")
        return report

    def metadata(self, report: LabReport) -> ReportMetadata:
        return self._metadata.load(report)

    def render_pdf(
        self, report: LabReport, items: list[LabResultItem], metadata: ReportMetadata
    ) -> bytes:
        return self._renderer.render(report, items, metadata)
