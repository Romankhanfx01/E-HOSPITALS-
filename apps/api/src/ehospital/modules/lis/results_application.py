"""Application service for laboratory results (Phase 3.4)."""

from __future__ import annotations

from uuid import UUID

from ehospital.shared.errors import NotFoundError

from .qc_ports import QcVerificationGate
from .results_domain import (
    LabResult,
    LabResultItem,
    classify_abnormal_flag,
)
from .results_ports import (
    LabResultRepository,
    ResultContextProvider,
    ResultLifecycleHooks,
)


class EnterLabResult:
    def __init__(
        self,
        *,
        lab_order_item_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        entered_by: UUID | None,
        items: list[LabResultItem],
    ) -> None:
        self.lab_order_item_id = lab_order_item_id
        self.hospital_id = hospital_id
        self.branch_id = branch_id
        self.entered_by = entered_by
        self.items = items


class LabResultService:
    def __init__(
        self,
        repo: LabResultRepository,
        qc_gate: QcVerificationGate | None = None,
        context: ResultContextProvider | None = None,
        hooks: ResultLifecycleHooks | None = None,
    ) -> None:
        self._repo = repo
        self._qc_gate = qc_gate
        self._context = context
        self._hooks = hooks

    def _enrich(self, result: LabResult, items: list[LabResultItem]) -> list[LabResultItem]:
        if self._context is None:
            return items
        contexts = self._context.resolve(lab_order_item_id=result.lab_order_item_id, items=items)
        enriched = [
            it.with_context(contexts[it.result_item_id]) if it.result_item_id in contexts else it
            for it in items
        ]
        # During draft entry we compute automatic H/L flags but retain the effective
        # range snapshot for later verification as well.
        return [
            LabResultItem(
                result_item_id=it.result_item_id,
                lab_result_id=it.lab_result_id,
                parameter_id=it.parameter_id,
                value_numeric=it.value_numeric,
                value_text=it.value_text,
                unit=it.unit,
                abnormal_flag=classify_abnormal_flag(
                    it.value_numeric, it.reference_range_low, it.reference_range_high
                )
                or it.abnormal_flag,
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
            for it in enriched
        ]

    def enter(self, cmd: EnterLabResult, *, actor_id: UUID) -> LabResult:
        result = LabResult.create(
            lab_order_item_id=cmd.lab_order_item_id,
            hospital_id=cmd.hospital_id,
            branch_id=cmd.branch_id,
            entered_by=cmd.entered_by,
            items=cmd.items,
        )
        result = LabResult(
            lab_result_id=result.lab_result_id,
            lab_order_item_id=result.lab_order_item_id,
            hospital_id=result.hospital_id,
            branch_id=result.branch_id,
            version_no=result.version_no,
            status=result.status,
            entered_by=result.entered_by,
            verified_by=result.verified_by,
            entered_at=result.entered_at,
            verified_at=result.verified_at,
            version=result.version,
            items=self._enrich(result, result.items),
            ordering_doctor_id=self._context.ordering_doctor_id(cmd.lab_order_item_id)
            if self._context
            else None,
        )
        self._repo.add(result)
        return result

    def get(self, result_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabResult:
        r = self._repo.get(result_id, hospital_id=hospital_id, branch_id=branch_id)
        if r is None:
            raise NotFoundError("lab result not found")
        return r

    def list_for_order_item(self, order_item_id: UUID) -> list[LabResult]:
        return self._repo.list_for_order_item(order_item_id)

    def list_published(
        self, *, hospital_id: UUID, branch_id: UUID, lab_order_item_id: UUID | None = None
    ) -> list[LabResult]:
        return self._repo.list_published(
            hospital_id=hospital_id, branch_id=branch_id, lab_order_item_id=lab_order_item_id
        )

    def submit(
        self, result_id: UUID, *, hospital_id: UUID, branch_id: UUID, version: int, actor_id: UUID
    ) -> LabResult:
        r = self.get(result_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = r.enter(version=version)
        return self._repo.update(updated, expected_version=version)

    def verify(
        self,
        result_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        verified_by: UUID,
    ) -> LabResult:
        r = self.get(result_id, hospital_id=hospital_id, branch_id=branch_id)
        items = self._enrich(r, r.items)
        updated = r.verify(version=version, verified_by=verified_by, items=items)
        if self._qc_gate is not None:
            self._qc_gate.assert_can_verify(
                r.lab_order_item_id, hospital_id=hospital_id, branch_id=branch_id
            )
        saved = self._repo.update(updated, expected_version=version)
        if self._hooks is not None:
            self._hooks.on_verify(saved, actor_id=verified_by)
        return saved

    def amend(
        self,
        result_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        items: list[LabResultItem],
        actor_id: UUID,
        amendment_reason: str,
    ) -> LabResult:
        r = self.get(result_id, hospital_id=hospital_id, branch_id=branch_id)
        if not amendment_reason.strip():
            raise ValueError("amendment_reason is required")
        amended = r.amend(
            version=version,
            items=items,
            actor_id=actor_id,
            amendment_reason=amendment_reason,
        )
        amended = LabResult(
            lab_result_id=amended.lab_result_id,
            lab_order_item_id=amended.lab_order_item_id,
            hospital_id=amended.hospital_id,
            branch_id=amended.branch_id,
            version_no=amended.version_no,
            status=amended.status,
            entered_by=amended.entered_by,
            verified_by=amended.verified_by,
            entered_at=amended.entered_at,
            verified_at=amended.verified_at,
            version=amended.version,
            items=self._enrich(amended, amended.items),
            amendment_reason=amended.amendment_reason,
            amended_from_result_id=amended.amended_from_result_id,
            ordering_doctor_id=amended.ordering_doctor_id,
            published_at=amended.published_at,
        )
        saved = self._repo.amend(r, amended, expected_version=version)
        if self._hooks is not None:
            self._hooks.on_amend(r, saved, actor_id=actor_id)
        return saved

    def cancel(
        self, result_id: UUID, *, hospital_id: UUID, branch_id: UUID, version: int, actor_id: UUID
    ) -> LabResult:
        r = self.get(result_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = r.cancel(version=version)
        return self._repo.update(updated, expected_version=version)
