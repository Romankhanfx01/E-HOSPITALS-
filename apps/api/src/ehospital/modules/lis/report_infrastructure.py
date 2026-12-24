"""PostgreSQL report repository, metadata lookup and pure-Python PDF rendering."""

from __future__ import annotations

from io import BytesIO
from typing import Any
from uuid import UUID

import qrcode  # type: ignore[import-untyped]
from reportlab.graphics.barcode import code128  # type: ignore[import-untyped]
from reportlab.lib.pagesizes import A4  # type: ignore[import-untyped]
from reportlab.pdfbase.pdfmetrics import stringWidth  # type: ignore[import-untyped]
from reportlab.pdfgen import canvas  # type: ignore[import-untyped]
from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from .report_domain import LabReport, ReportMetadata, ReportOrderContext
from .report_ports import LabReportRepository, ReportMetadataProvider, ReportPdfRenderer
from .results_domain import LabResultItem

_REPORT_COLUMNS = (
    "lab_report_id, report_no, lab_result_id, lab_order_item_id, lab_order_id, "
    "hospital_id, branch_id, patient_id, sample_id, verified_by, verified_at, "
    "collected_at, reported_at, is_amended, amendment_reason, "
    "supersedes_report_id, authenticity_code, version"
)


def _uuid(value: Any) -> UUID | None:
    return UUID(str(value)) if value is not None else None


class PgLabReportRepository(LabReportRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_row(row: Row[Any]) -> LabReport:
        m = row._mapping
        return LabReport(
            lab_report_id=UUID(str(m["lab_report_id"])),
            report_no=str(m["report_no"]),
            lab_result_id=UUID(str(m["lab_result_id"])),
            lab_order_item_id=UUID(str(m["lab_order_item_id"])),
            lab_order_id=UUID(str(m["lab_order_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            patient_id=UUID(str(m["patient_id"])),
            sample_id=_uuid(m["sample_id"]),
            verified_by=UUID(str(m["verified_by"])),
            verified_at=m["verified_at"],
            collected_at=m["collected_at"],
            reported_at=m["reported_at"],
            is_amended=bool(m["is_amended"]),
            amendment_reason=m["amendment_reason"],
            supersedes_report_id=_uuid(m["supersedes_report_id"]),
            authenticity_code=str(m["authenticity_code"]),
            version=int(m["version"]),
        )

    def add(self, report: LabReport) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.lab_reports (" + _REPORT_COLUMNS + ", created_at) "  # nosec B608 - static column list; bound params
                "VALUES (:id, :no, :rid, :oi, :oid, :h, :b, :pid, :sid, :vb, :vat, "
                ":cat, :rat, :am, :ar, :sri, :ac, :ver, now())"
            ),
            {
                "id": str(report.lab_report_id),
                "no": report.report_no,
                "rid": str(report.lab_result_id),
                "oi": str(report.lab_order_item_id),
                "oid": str(report.lab_order_id),
                "h": str(report.hospital_id),
                "b": str(report.branch_id),
                "pid": str(report.patient_id),
                "sid": str(report.sample_id) if report.sample_id else None,
                "vb": str(report.verified_by),
                "vat": report.verified_at,
                "cat": report.collected_at,
                "rat": report.reported_at,
                "am": report.is_amended,
                "ar": report.amendment_reason,
                "sri": str(report.supersedes_report_id) if report.supersedes_report_id else None,
                "ac": report.authenticity_code,
                "ver": report.version,
            },
        )

    def get(self, report_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabReport | None:
        row = self._session.execute(
            text(
                "SELECT " + _REPORT_COLUMNS + " FROM ehospital.lab_reports "  # nosec B608 - static column list; bound params
                "WHERE lab_report_id = :id AND hospital_id = :h AND branch_id = :b"
            ),
            {"id": str(report_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        return self._to_row(row) if row is not None else None

    def latest_for_result(self, lab_result_id: UUID) -> LabReport | None:
        row = self._session.execute(
            text(
                "SELECT " + _REPORT_COLUMNS + " FROM ehospital.lab_reports "  # nosec B608 - static column list; bound params
                "WHERE lab_result_id = :rid ORDER BY reported_at DESC, version DESC LIMIT 1"
            ),
            {"rid": str(lab_result_id)},
        ).fetchone()
        return self._to_row(row) if row is not None else None

    def latest_for_order_item(self, lab_order_item_id: UUID) -> LabReport | None:
        row = self._session.execute(
            text(
                "SELECT " + _REPORT_COLUMNS + " FROM ehospital.lab_reports "  # nosec B608 - static column list; bound params
                "WHERE lab_order_item_id = :oi ORDER BY reported_at DESC, version DESC LIMIT 1"
            ),
            {"oi": str(lab_order_item_id)},
        ).fetchone()
        return self._to_row(row) if row is not None else None

    def find_by_authenticity_code(
        self, code: str, *, hospital_id: UUID, branch_id: UUID
    ) -> LabReport | None:
        row = self._session.execute(
            text(
                "SELECT " + _REPORT_COLUMNS + " FROM ehospital.lab_reports "  # nosec B608 - static column list; bound params
                "WHERE authenticity_code = :code AND hospital_id = :h AND branch_id = :b "
                "ORDER BY reported_at DESC LIMIT 1"
            ),
            {"code": code, "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        return self._to_row(row) if row is not None else None

    def list_for_result(
        self, lab_result_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> list[LabReport]:
        rows = self._session.execute(
            text(
                "SELECT " + _REPORT_COLUMNS + " FROM ehospital.lab_reports "  # nosec B608 - static column list; bound params
                "WHERE lab_result_id = :rid AND hospital_id = :h AND branch_id = :b "
                "ORDER BY reported_at DESC, version DESC"
            ),
            {"rid": str(lab_result_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [self._to_row(r) for r in rows]

    def list_for_hospital(self, *, hospital_id: UUID, branch_id: UUID) -> list[LabReport]:
        rows = self._session.execute(
            text(
                "SELECT " + _REPORT_COLUMNS + " FROM ehospital.lab_reports "  # nosec B608 - static column list; bound params
                "WHERE hospital_id = :h AND branch_id = :b ORDER BY reported_at DESC"
            ),
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [self._to_row(r) for r in rows]


class PgReportMetadataProvider(ReportMetadataProvider):
    def __init__(self, session: Session, verification_base_url: str) -> None:
        self._session = session
        self._verification_base_url = verification_base_url

    def load(self, report: LabReport) -> ReportMetadata:
        row = self._session.execute(
            text(
                "SELECT h.name, h.code, b.name, "
                "p.full_name, p.mrn, "
                "pv.visit_no, ls.barcode, "
                "trim(coalesce(s.full_name, u.username)), "
                "lo.lab_order_id "
                "FROM ehospital.lab_orders lo "
                "JOIN ehospital.patient_visits pv ON pv.visit_id = lo.visit_id "
                "JOIN ehospital.patients p ON p.patient_id = pv.patient_id "
                "JOIN ehospital.hospitals h ON h.hospital_id = :h "
                "JOIN ehospital.branches b ON b.branch_id = :b "
                "JOIN ehospital.users u ON u.user_id = :vb "
                "LEFT JOIN ehospital.staff s ON s.user_id = u.user_id "
                "LEFT JOIN ehospital.lab_samples ls ON ls.lab_order_item_id = :oi "
                "WHERE lo.lab_order_id = :loid LIMIT 1"
            ),
            {
                "h": str(report.hospital_id),
                "b": str(report.branch_id),
                "vb": str(report.verified_by),
                "oi": str(report.lab_order_item_id),
                "loid": str(report.lab_order_id),
            },
        ).fetchone()
        if row is None:
            raise ValueError("report metadata not found")
        param_rows = self._session.execute(
            text("SELECT parameter_id, name FROM ehospital.lab_parameters")
        ).fetchall()
        return ReportMetadata(
            hospital_name=str(row[0]),
            hospital_code=str(row[1]),
            branch_name=str(row[2]),
            patient_name=" ".join(str(row[3]).split()),
            mrn=str(row[4]),
            order_ref=f"{row[5]} / {row[8]}",
            sample_barcode=row[6],
            verifier_name=str(row[7]),
            parameter_names={UUID(str(r[0])): str(r[1]) for r in param_rows},
            verification_base_url=self._verification_base_url,
        )

    def order_context(self, lab_order_item_id: UUID) -> ReportOrderContext:
        row = self._session.execute(
            text(
                "SELECT lo.lab_order_id, pv.patient_id, ls.sample_id, ls.collected_at "
                "FROM ehospital.lab_order_items loi "
                "JOIN ehospital.lab_orders lo ON lo.lab_order_id = loi.lab_order_id "
                "JOIN ehospital.patient_visits pv ON pv.visit_id = lo.visit_id "
                "LEFT JOIN ehospital.lab_samples ls "
                "ON ls.lab_order_item_id = loi.lab_order_item_id "
                "WHERE loi.lab_order_item_id = :oi LIMIT 1"
            ),
            {"oi": str(lab_order_item_id)},
        ).fetchone()
        if row is None:
            raise ValueError("lab order item not found for report")
        return ReportOrderContext(
            lab_order_id=UUID(str(row[0])),
            patient_id=UUID(str(row[1])),
            sample_id=_uuid(row[2]),
            collected_at=row[3],
        )


class ReportLabPdfRenderer(ReportPdfRenderer):
    """Deterministic PDF report with header, ranges/flags, verifier, QR and barcode."""

    def render(
        self, report: LabReport, items: list[LabResultItem], metadata: ReportMetadata
    ) -> bytes:
        buf = BytesIO()
        page_w, page_h = A4
        left = 46
        right = page_w - 46
        c = canvas.Canvas(buf, pagesize=A4)
        c.setTitle(f"Laboratory Report {report.report_no}")
        c.setAuthor(metadata.hospital_name)
        c.setSubject("Synthetic laboratory report")

        def _text(value: str, x: float, y: float, *, size: float = 9, bold: bool = False) -> None:
            c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
            c.drawString(x, y, value)

        y = page_h - 48
        _text(metadata.hospital_name, left, y, size=17, bold=True)
        y -= 18
        _text(f"{metadata.hospital_code} | {metadata.branch_name}", left, y, size=10)
        _text(
            "LABORATORY REPORT",
            right - stringWidth("LABORATORY REPORT", "Helvetica-Bold", 13),
            y,
            size=13,
            bold=True,
        )
        y -= 16
        c.setLineWidth(1)
        c.line(left, y, right, y)
        y -= 22

        if report.is_amended:
            c.setFillColorRGB(0.75, 0.12, 0.12)
            c.rect(left, y - 6, right - left, 22, fill=1, stroke=0)
            c.setFillColorRGB(1, 1, 1)
            _text("AMENDED REPORT - SUPERSEDES PREVIOUS VERSION", left + 8, y, size=10, bold=True)
            c.setFillColorRGB(0, 0, 0)
            y -= 30

        def _meta_pair(label: str, value: str, x: float) -> None:
            _text(label, x, y, size=8, bold=True)
            _text(value[:90], x, y - 12, size=9)

        _meta_pair("PATIENT", metadata.patient_name, left)
        _meta_pair("MRN", metadata.mrn, left + 255)
        y -= 32
        _meta_pair("ORDER / VISIT", metadata.order_ref, left)
        _meta_pair("ORDER ITEM ID", str(report.lab_order_item_id), left + 255)
        y -= 32
        _meta_pair("SAMPLE ID", str(report.sample_id or "-"), left)
        _meta_pair("SAMPLE BARCODE", metadata.sample_barcode or "-", left + 255)
        y -= 32
        _meta_pair(
            "COLLECTED AT",
            report.collected_at.strftime("%Y-%m-%d %H:%M UTC")
            if report.collected_at
            else "Not recorded",
            left,
        )
        _meta_pair("REPORTED AT", report.reported_at.strftime("%Y-%m-%d %H:%M UTC"), left + 255)
        y -= 32
        _meta_pair("VERIFIED BY", metadata.verifier_name, left)
        _meta_pair("REPORT NO", report.report_no, left + 255)
        y -= 30
        c.setLineWidth(0.5)
        c.line(left, y, right, y)
        y -= 20

        cols = [
            ("PARAMETER", 0),
            ("RESULT", 200),
            ("UNIT", 285),
            ("REF RANGE", 340),
            ("FLAG", 450),
        ]
        for label, offset in cols:
            _text(label, left + offset, y, size=8, bold=True)
        y -= 14
        c.line(left, y, right, y)
        y -= 16
        for it in items:
            if y < 150:
                c.showPage()
                y = page_h - 60
            name = metadata.parameter_names.get(it.parameter_id, str(it.parameter_id))
            value = (
                f"{it.value_numeric:g}" if it.value_numeric is not None else (it.value_text or "-")
            )
            flag = it.abnormal_flag or ""
            if it.delta_flag:
                flag = f"{flag} {it.delta_flag}".strip()
            _text(name[:34], left, y, size=9)
            _text(
                value[:16],
                left + 200,
                y,
                size=9,
                bold=bool(it.abnormal_flag and it.abnormal_flag not in ("NORMAL",)),
            )
            _text((it.unit or "-")[:12], left + 285, y, size=9)
            _text((it.reference_range_display or "-")[:18], left + 340, y, size=9)
            _text(flag[:18], left + 450, y, size=9, bold=bool(flag))
            y -= 18

        y -= 10
        c.line(left, y, right, y)
        y -= 18
        if report.is_amended and report.amendment_reason:
            _text("AMENDMENT REASON:", left, y, size=8, bold=True)
            c.setFont("Helvetica", 9)
            c.drawString(left, y - 12, report.amendment_reason[:110])
            y -= 32

        verify_url = f"{metadata.verification_base_url.rstrip('/')}?code={report.authenticity_code}"
        _text("AUTHENTICITY VERIFICATION", left, y, size=8, bold=True)
        _text(verify_url[:88], left, y - 12, size=8)
        _text(f"Authenticity code: {report.authenticity_code}", left, y - 24, size=8)

        qr = qrcode.QRCode(border=2, box_size=1)
        qr.add_data(verify_url)
        qr.make(fit=True)
        matrix = qr.get_matrix()
        box = 2.2
        qr_x, qr_y = right - len(matrix) * box - 6, 52
        c.setFillColorRGB(0, 0, 0)
        for row_idx, row in enumerate(matrix):
            for col_idx, filled in enumerate(row):
                if filled:
                    c.rect(
                        qr_x + col_idx * box,
                        qr_y + (len(matrix) - 1 - row_idx) * box,
                        box,
                        box,
                        fill=1,
                        stroke=0,
                    )
        barcode = code128.Code128(report.report_no, barHeight=24, barWidth=0.9)
        barcode.drawOn(c, left, 52)
        c.setFont("Helvetica", 7)
        c.drawString(left, 40, report.report_no)
        c.showPage()
        c.save()
        return buf.getvalue()
