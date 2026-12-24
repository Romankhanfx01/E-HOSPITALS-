"""Atomic side effects for laboratory verification and amendment (LAB-006..LAB-009)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from ehospital.shared.audit import AuditEvent, AuditWriter
from ehospital.shared.correlation import get_correlation_id

from .critical_alerts_application import CriticalAlertService
from .critical_alerts_infrastructure import (
    PgAlertDeliveryRepository,
    PgLabNotificationRepository,
    PgRecipientLookup,
)
from .critical_values_application import CreateLabCriticalValue, LabCriticalValueService
from .critical_values_infrastructure import PgLabCriticalValueRepository
from .report_application import LabReportService
from .report_infrastructure import (
    PgLabReportRepository,
    PgReportMetadataProvider,
    ReportLabPdfRenderer,
)
from .results_domain import LabResult, is_critical_breach
from .results_ports import ResultLifecycleHooks


class ResultLifecycle(ResultLifecycleHooks):
    def __init__(
        self,
        *,
        db: Session,
        audit: AuditWriter,
        secret_key: str,
        verification_base_url: str = "",
    ) -> None:
        self._audit = audit
        self._reports = LabReportService(
            repo=PgLabReportRepository(db),
            metadata=PgReportMetadataProvider(db, verification_base_url),
            renderer=ReportLabPdfRenderer(),
            secret_key=secret_key,
        )
        self._critical_repo = PgLabCriticalValueRepository(db)
        self._critical = LabCriticalValueService(self._critical_repo)
        self._alerts = CriticalAlertService(
            deliveries=PgAlertDeliveryRepository(db),
            notifications=PgLabNotificationRepository(db),
            recipients=PgRecipientLookup(db),
            critical_repo=self._critical_repo,
        )

    def _audit_event(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: UUID,
        actor: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        reason: str | None = None,
        after: dict[str, object] | None = None,
    ) -> None:
        self._audit.append(
            AuditEvent(
                actor=str(actor),
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                before=None,
                after=after if after is not None else {"status": "PUBLISHED"},
                reason=reason,
                correlation_id=get_correlation_id(),
                hospital_id=hospital_id,
                branch_id=branch_id,
            )
        )

    def _auto_critical(self, result: LabResult, *, actor_id: UUID) -> None:
        for item in result.items:
            if not is_critical_breach(item.value_numeric, item.critical_low, item.critical_high):
                continue
            if self._critical_repo.exists_for_result(result.lab_result_id, item.parameter_id):
                continue
            value = self._critical.create(
                CreateLabCriticalValue(
                    lab_result_id=result.lab_result_id,
                    lab_order_item_id=result.lab_order_item_id,
                    hospital_id=result.hospital_id,
                    branch_id=result.branch_id,
                    parameter_id=item.parameter_id,
                    value_numeric=item.value_numeric,
                    value_text=item.value_text,
                    unit=item.unit,
                )
            )
            self._alerts.dispatch_critical(value, actor_id=actor_id)
            self._audit_event(
                action="lab:critical:create",
                entity_type="lab_critical_value",
                entity_id=value.critical_value_id,
                actor=actor_id,
                hospital_id=result.hospital_id,
                branch_id=result.branch_id,
                reason="Automatic critical-limit breach detection",
            )

    def on_verify(self, result: LabResult, *, actor_id: UUID) -> None:
        self._audit_event(
            action="lab:result:verify",
            entity_type="lab_result",
            entity_id=result.lab_result_id,
            actor=actor_id,
            hospital_id=result.hospital_id,
            branch_id=result.branch_id,
            after={
                "status": result.status,
                "version": result.version,
                "verified_by": str(result.verified_by),
            },
        )
        report = self._reports.create_for_result(result)
        self._audit_event(
            action="lab:report:create",
            entity_type="lab_report",
            entity_id=report.lab_report_id,
            actor=actor_id,
            hospital_id=result.hospital_id,
            branch_id=result.branch_id,
            after={"report_no": report.report_no, "authenticity_code": report.authenticity_code},
        )
        self._auto_critical(result, actor_id=actor_id)

    def on_amend(self, original: LabResult, amended: LabResult, *, actor_id: UUID) -> None:
        self._audit_event(
            action="lab:result:amend",
            entity_type="lab_result",
            entity_id=amended.lab_result_id,
            actor=actor_id,
            hospital_id=amended.hospital_id,
            branch_id=amended.branch_id,
            reason=amended.amendment_reason,
            after={
                "status": amended.status,
                "version_no": amended.version_no,
                "amended_from_result_id": str(original.lab_result_id),
            },
        )
        prior = self._reports.latest_for_order_item(amended.lab_order_item_id)
        report = self._reports.create_for_result(
            amended, supersedes_report_id=prior.lab_report_id if prior else None
        )
        self._alerts.notify_amendment(amended, actor_id=actor_id)
        self._audit_event(
            action="lab:report:amend",
            entity_type="lab_report",
            entity_id=report.lab_report_id,
            actor=actor_id,
            hospital_id=amended.hospital_id,
            branch_id=amended.branch_id,
            reason=amended.amendment_reason,
            after={
                "report_no": report.report_no,
                "supersedes_report_id": str(report.supersedes_report_id)
                if report.supersedes_report_id
                else None,
            },
        )
        self._auto_critical(amended, actor_id=actor_id)
