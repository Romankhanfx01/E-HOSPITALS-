"""Laboratory samples application (Phase 3.3, LAB-001)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from ehospital.shared.errors import NotFoundError

from .samples_domain import LabSample
from .samples_ports import LabSampleRepository


@dataclass(frozen=True, slots=True)
class CreateLabSample:
    lab_order_item_id: UUID
    barcode: str
    specimen_type: str


class LabSampleService:
    def __init__(self, repo: LabSampleRepository) -> None:
        self._repo = repo

    def create(self, cmd: CreateLabSample, actor_id: UUID) -> LabSample:
        sample = LabSample.create(
            lab_order_item_id=cmd.lab_order_item_id,
            barcode=cmd.barcode,
            specimen_type=cmd.specimen_type,
        )
        return self._repo.create(sample)

    def get(self, sample_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabSample:
        s = self._repo.get(sample_id, hospital_id=hospital_id, branch_id=branch_id)
        if s is None:
            raise NotFoundError("sample not found")
        return s

    def list_for_order_item(self, order_item_id: UUID) -> list[LabSample]:
        return self._repo.list_for_order_item(order_item_id)

    def receive(
        self, sample_id: UUID, *, hospital_id: UUID, branch_id: UUID, version: int, actor_id: UUID
    ) -> LabSample:
        s = self.get(sample_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = s.receive(version=version)
        return self._repo.update(updated, expected_version=version)

    def reject(
        self,
        sample_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        reason: str,
        actor_id: UUID,
    ) -> LabSample:
        s = self.get(sample_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = s.reject(version=version, reason=reason)
        return self._repo.update(updated, expected_version=version)

    def recollect(
        self,
        sample_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        new_barcode: str,
        actor_id: UUID,
    ) -> LabSample:
        s = self.get(sample_id, hospital_id=hospital_id, branch_id=branch_id)
        new_sample = s.recollect(version=version, new_barcode=new_barcode)
        return self._repo.create(new_sample)
