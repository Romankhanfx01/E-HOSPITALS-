"""Ports for laboratory reports."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .report_domain import LabReport, ReportMetadata, ReportOrderContext
from .results_domain import LabResultItem


class LabReportRepository(Protocol):
    def add(self, report: LabReport) -> None: ...
    def get(self, report_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabReport | None: ...
    def latest_for_result(self, lab_result_id: UUID) -> LabReport | None: ...
    def latest_for_order_item(self, lab_order_item_id: UUID) -> LabReport | None: ...
    def find_by_authenticity_code(
        self, code: str, *, hospital_id: UUID, branch_id: UUID
    ) -> LabReport | None: ...
    def list_for_result(
        self, lab_result_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[LabReport]: ...
    def list_for_hospital(self, *, hospital_id: UUID, branch_id: UUID) -> list[LabReport]: ...


class ReportMetadataProvider(Protocol):
    def load(self, report: LabReport) -> ReportMetadata: ...
    def order_context(self, lab_order_item_id: UUID) -> ReportOrderContext: ...


class ReportPdfRenderer(Protocol):
    def render(
        self, report: LabReport, items: list[LabResultItem], metadata: ReportMetadata
    ) -> bytes: ...
