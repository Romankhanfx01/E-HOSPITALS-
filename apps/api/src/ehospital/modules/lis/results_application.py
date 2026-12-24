"""Application service for laboratory results (Phase 3.4)."""

from __future__ import annotations

from uuid import UUID

from ehospital.shared.errors import NotFoundError

from .qc_ports import QcVerificationGate
from .results_domain import LabResult, LabResultItem
from .results_ports import LabResultRepository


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
        self, repo: LabResultRepository, qc_gate: QcVerificationGate | None = None
    ) -> None:
        self._repo = repo
        self._qc_gate = qc_gate

    def enter(self, cmd: EnterLabResult, *, actor_id: UUID) -> LabResult:
        result = LabResult.create(
            lab_order_item_id=cmd.lab_order_item_id,
            hospital_id=cmd.hospital_id,
            branch_id=cmd.branch_id,
            entered_by=cmd.entered_by,
            items=cmd.items,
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
        updated = r.verify(version=version, verified_by=verified_by)
        if self._qc_gate is not None:
            self._qc_gate.assert_can_verify(
                r.lab_order_item_id, hospital_id=hospital_id, branch_id=branch_id
            )
        return self._repo.update(updated, expected_version=version)

    def amend(
        self,
        result_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        items: list[LabResultItem],
        actor_id: UUID,
    ) -> LabResult:
        r = self.get(result_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = r.amend(version=version, items=items)
        return self._repo.update(updated, expected_version=version)

    def cancel(
        self,
        result_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        actor_id: UUID,
    ) -> LabResult:
        r = self.get(result_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = r.cancel(version=version)
        return self._repo.update(updated, expected_version=version)
