"""HTTP API for laboratory PDF reports and verified-only publish views (LAB-005,
LAB-006, LAB-009)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ehospital.config import get_settings
from ehospital.modules.identity.contracts import CurrentUser, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.shared.errors import NotFoundError

from .report_application import LabReportService
from .report_domain import LabReport, ReportMetadata
from .report_infrastructure import (
    PgLabReportRepository,
    PgReportMetadataProvider,
    ReportLabPdfRenderer,
)
from .results_api import LabResultOut
from .results_api import _to_out as _result_to_out
from .results_domain import LabResultItem
from .results_infrastructure import PgLabResultRepository

router = APIRouter(prefix="/api/v1/lab", tags=["laboratory reports"])


def _verification_base_url(request: Request) -> str:
    configured = get_settings().lab_verification_base_url.strip()
    base = configured or str(request.base_url).rstrip("/")
    return f"{base.rstrip('/')}/api/v1/lab/reports/verify"


def _svc(db: Session, request: Request) -> LabReportService:
    settings = get_settings()
    return LabReportService(
        repo=PgLabReportRepository(db),
        metadata=PgReportMetadataProvider(db, _verification_base_url(request)),
        renderer=ReportLabPdfRenderer(),
        secret_key=settings.secret_key or settings.jwt_secret_key,
    )


class ReportItemOut(BaseModel):
    result_item_id: UUID
    parameter_id: UUID
    parameter_name: str | None = None
    value_numeric: float | None
    value_text: str | None
    unit: str | None
    abnormal_flag: str | None
    reference_range_display: str | None = None
    delta_flag: str | None = None
    comment: str | None = None


class LabReportOut(BaseModel):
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
    version: int
    hospital_name: str | None = None
    branch_name: str | None = None
    patient_name: str | None = None
    mrn: str | None = None
    order_ref: str | None = None
    sample_barcode: str | None = None
    verifier_name: str | None = None
    verification_url: str | None = None
    items: list[ReportItemOut] = []


def _to_out(
    report: LabReport,
    items: list[LabResultItem],
    metadata: ReportMetadata | None,
) -> LabReportOut:
    names = metadata.parameter_names if metadata is not None else {}
    return LabReportOut(
        lab_report_id=report.lab_report_id,
        report_no=report.report_no,
        lab_result_id=report.lab_result_id,
        lab_order_item_id=report.lab_order_item_id,
        lab_order_id=report.lab_order_id,
        hospital_id=report.hospital_id,
        branch_id=report.branch_id,
        patient_id=report.patient_id,
        sample_id=report.sample_id,
        verified_by=report.verified_by,
        verified_at=report.verified_at,
        collected_at=report.collected_at,
        reported_at=report.reported_at,
        is_amended=report.is_amended,
        amendment_reason=report.amendment_reason,
        supersedes_report_id=report.supersedes_report_id,
        authenticity_code=report.authenticity_code,
        version=report.version,
        hospital_name=metadata.hospital_name if metadata else None,
        branch_name=metadata.branch_name if metadata else None,
        patient_name=metadata.patient_name if metadata else None,
        mrn=metadata.mrn if metadata else None,
        order_ref=metadata.order_ref if metadata else None,
        sample_barcode=metadata.sample_barcode if metadata else None,
        verifier_name=metadata.verifier_name if metadata else None,
        verification_url=(
            f"{metadata.verification_base_url.rstrip('/')}?code={report.authenticity_code}"
            if metadata is not None
            else None
        ),
        items=[
            ReportItemOut(
                result_item_id=it.result_item_id,
                parameter_id=it.parameter_id,
                parameter_name=names.get(it.parameter_id),
                value_numeric=it.value_numeric,
                value_text=it.value_text,
                unit=it.unit,
                abnormal_flag=it.abnormal_flag,
                reference_range_display=it.reference_range_display,
                delta_flag=it.delta_flag,
                comment=it.comment,
            )
            for it in items
        ],
    )


def _safe_metadata(svc: LabReportService, report: LabReport) -> ReportMetadata | None:
    try:
        return svc.metadata(report)
    except ValueError:
        return None


def _pdf_response(
    svc: LabReportService, items: list[LabResultItem], report: LabReport, metadata: ReportMetadata
) -> Response:
    pdf = svc.render_pdf(report, items, metadata)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report.report_no}.pdf"'},
    )


@router.get("/reports/verify", response_model=LabReportOut)
def verify_report_authenticity(
    request: Request,
    code: str,
    user: CurrentUser = Depends(require_permissions("lab:report_read")),
    db: Session = Depends(get_db),
) -> LabReportOut:
    svc = _svc(db, request)
    report = svc.find_by_authenticity_code(
        code, hospital_id=user.hospital_id, branch_id=user.branch_id
    )
    items = PgLabResultRepository(db).items_for(report.lab_result_id)
    return _to_out(report, items, _safe_metadata(svc, report))


@router.get("/reports", response_model=list[LabReportOut])
def list_reports(
    request: Request,
    lab_result_id: UUID | None = None,
    user: CurrentUser = Depends(require_permissions("lab:report_read")),
    db: Session = Depends(get_db),
) -> list[LabReportOut]:
    svc = _svc(db, request)
    if lab_result_id is not None:
        reports = svc.list_for_result(
            lab_result_id, hospital_id=user.hospital_id, branch_id=user.branch_id
        )
    else:
        reports = svc.list_for_hospital(hospital_id=user.hospital_id, branch_id=user.branch_id)
    result_repo = PgLabResultRepository(db)
    return [
        _to_out(r, result_repo.items_for(r.lab_result_id), _safe_metadata(svc, r)) for r in reports
    ]


@router.get("/reports/{report_id}", response_model=LabReportOut)
def get_report(
    report_id: UUID,
    request: Request,
    user: CurrentUser = Depends(require_permissions("lab:report_read")),
    db: Session = Depends(get_db),
) -> LabReportOut:
    svc = _svc(db, request)
    report = svc.get(report_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
    items = PgLabResultRepository(db).items_for(report.lab_result_id)
    return _to_out(report, items, _safe_metadata(svc, report))


@router.get("/reports/{report_id}/pdf")
def get_report_pdf(
    report_id: UUID,
    request: Request,
    user: CurrentUser = Depends(require_permissions("lab:report_read")),
    db: Session = Depends(get_db),
) -> Response:
    svc = _svc(db, request)
    report = svc.get(report_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
    metadata = svc.metadata(report)
    items = PgLabResultRepository(db).items_for(report.lab_result_id)  # noqa: SLF001
    return _pdf_response(svc, items, report, metadata)


@router.get("/published/results", response_model=list[LabResultOut])
def list_published_results(
    lab_order_item_id: UUID | None = None,
    user: CurrentUser = Depends(require_permissions("lab:publish_read")),
    db: Session = Depends(get_db),
) -> list[LabResultOut]:
    """Verified/approved results only; draft and entered results stay invisible."""
    from .results_application import LabResultService

    results = LabResultService(PgLabResultRepository(db)).list_published(
        hospital_id=user.hospital_id, branch_id=user.branch_id, lab_order_item_id=lab_order_item_id
    )
    return [_result_to_out(r) for r in results]


@router.get("/published/reports/{report_id}", response_model=LabReportOut)
def get_published_report(
    report_id: UUID,
    request: Request,
    user: CurrentUser = Depends(require_permissions("lab:publish_read")),
    db: Session = Depends(get_db),
) -> LabReportOut:
    """Published report view: only reports tied to verified/amended results."""
    svc = _svc(db, request)
    report = svc.get(report_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
    result = PgLabResultRepository(db).get(
        report.lab_result_id, hospital_id=user.hospital_id, branch_id=user.branch_id
    )
    if (
        result is None
        or result.status not in ("VERIFIED", "AMENDED")
        or result.published_at is None
    ):
        raise NotFoundError("lab report not found")
    items = PgLabResultRepository(db).items_for(report.lab_result_id)
    return _to_out(report, items, _safe_metadata(svc, report))
