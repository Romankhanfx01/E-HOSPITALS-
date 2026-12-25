"""Application service for Phase 5 Radiology (RAD-001…005)."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from ehospital.shared.audit import AuditEvent, AuditWriter
from ehospital.shared.correlation import get_correlation_id
from ehospital.shared.errors import NotFoundError

from .ports import RadiologyRepository


class RadiologyService:
    def __init__(self, repo: RadiologyRepository, audit: AuditWriter) -> None:
        self._repo = repo
        self._audit = audit

    def _event(
        self,
        *,
        actor_id: UUID,
        action: str,
        entity_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
    ) -> None:
        self._audit.append(
            AuditEvent(
                actor=str(actor_id),
                action=action,
                entity_type="radiology_record",
                entity_id=entity_id,
                before=before,
                after=after,
                reason=None,
                correlation_id=get_correlation_id() or str(uuid4()),
                hospital_id=hospital_id,
                branch_id=branch_id,
            )
        )

    def create(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID,
        doctor_id: UUID | None,
        test_type: str,
        test_name: str,
        created_by: UUID,
    ) -> dict[str, Any]:
        record = self._repo.create_record(
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            doctor_id=doctor_id,
            test_type=test_type,
            test_name=test_name,
            created_by=created_by,
        )
        self._event(
            actor_id=created_by,
            action="radiology:record_create",
            entity_id=UUID(str(record["radiology_id"])),
            hospital_id=hospital_id,
            branch_id=branch_id,
            after={"test_type": record["test_type"], "test_name": record["test_name"]},
        )
        return record

    def list(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        patient_id: UUID | None = None,
        search: str | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        return self._repo.list_records(
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            search=search,
            status=status,
            offset=offset,
            limit=limit,
        )

    def get(self, radiology_id: UUID, *, hospital_id: UUID) -> dict[str, Any]:
        record = self._repo.get_record(radiology_id, hospital_id=hospital_id)
        if record is None:
            raise NotFoundError("radiology record not found")
        return record

    def report(
        self,
        radiology_id: UUID,
        *,
        hospital_id: UUID,
        report_text: str,
        expected_version: int,
        updated_by: UUID,
    ) -> dict[str, Any]:
        before = self.get(radiology_id, hospital_id=hospital_id)
        updated = self._repo.update_report(
            radiology_id,
            hospital_id=hospital_id,
            report_text=report_text,
            expected_version=expected_version,
            updated_by=updated_by,
        )
        self._event(
            actor_id=updated_by,
            action="radiology:record_report",
            entity_id=radiology_id,
            hospital_id=hospital_id,
            branch_id=UUID(str(before["branch_id"])),
            before={"status": before["status"], "version": before["version"]},
            after={"status": updated["status"], "version": updated["version"]},
        )
        return updated

    def refund(
        self,
        radiology_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        updated_by: UUID,
    ) -> dict[str, Any]:
        before = self.get(radiology_id, hospital_id=hospital_id)
        updated = self._repo.mark_refunded(
            radiology_id,
            hospital_id=hospital_id,
            expected_version=expected_version,
            updated_by=updated_by,
        )
        self._event(
            actor_id=updated_by,
            action="radiology:record_refund",
            entity_id=radiology_id,
            hospital_id=hospital_id,
            branch_id=UUID(str(before["branch_id"])),
            before={"status": before["status"], "version": before["version"]},
            after={"status": updated["status"], "version": updated["version"]},
        )
        return updated

    def delete(
        self,
        radiology_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        deleted_by: UUID,
    ) -> dict[str, Any]:
        before = self.get(radiology_id, hospital_id=hospital_id)
        deleted = self._repo.soft_delete(
            radiology_id,
            hospital_id=hospital_id,
            expected_version=expected_version,
            deleted_by=deleted_by,
        )
        self._event(
            actor_id=deleted_by,
            action="radiology:record_soft_delete",
            entity_id=radiology_id,
            hospital_id=hospital_id,
            branch_id=UUID(str(before["branch_id"])),
            before={"status": before["status"], "version": before["version"]},
            after={"deleted": True, "version": deleted["version"]},
        )
        return deleted
