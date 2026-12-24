"""Application service for laboratory critical values (Phase 3.5)."""

from __future__ import annotations

from uuid import UUID

from ehospital.shared.errors import NotFoundError

from .critical_values_domain import LabCriticalValue
from .critical_values_ports import LabCriticalValueRepository


class CreateLabCriticalValue:
    def __init__(
        self,
        *,
        lab_result_id: UUID,
        lab_order_item_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        parameter_id: UUID,
        value_numeric: float | None,
        value_text: str | None,
        unit: str | None,
    ) -> None:
        self.lab_result_id = lab_result_id
        self.lab_order_item_id = lab_order_item_id
        self.hospital_id = hospital_id
        self.branch_id = branch_id
        self.parameter_id = parameter_id
        self.value_numeric = value_numeric
        self.value_text = value_text
        self.unit = unit


class LabCriticalValueService:
    def __init__(self, repo: LabCriticalValueRepository) -> None:
        self._repo = repo

    def create(self, cmd: CreateLabCriticalValue) -> LabCriticalValue:
        value = LabCriticalValue.create(
            lab_result_id=cmd.lab_result_id,
            lab_order_item_id=cmd.lab_order_item_id,
            hospital_id=cmd.hospital_id,
            branch_id=cmd.branch_id,
            parameter_id=cmd.parameter_id,
            value_numeric=cmd.value_numeric,
            value_text=cmd.value_text,
            unit=cmd.unit,
        )
        self._repo.add(value)
        return value

    def get(
        self,
        critical_value_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
    ) -> LabCriticalValue:
        v = self._repo.get(critical_value_id, hospital_id=hospital_id, branch_id=branch_id)
        if v is None:
            raise NotFoundError("critical value not found")
        return v

    def list_unacknowledged(self, *, hospital_id: UUID, branch_id: UUID) -> list[LabCriticalValue]:
        return self._repo.list_unacknowledged(hospital_id=hospital_id, branch_id=branch_id)

    def acknowledge(
        self,
        critical_value_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        acknowledged_by: UUID,
        acknowledged_note: str | None = None,
    ) -> LabCriticalValue:
        v = self.get(critical_value_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = v.acknowledge(
            version=version,
            acknowledged_by=acknowledged_by,
            acknowledged_note=acknowledged_note,
        )
        return self._repo.update(updated, expected_version=version)

    def resolve(
        self,
        critical_value_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        version: int,
        resolved_by: UUID,
        resolved_note: str | None = None,
    ) -> LabCriticalValue:
        v = self.get(critical_value_id, hospital_id=hospital_id, branch_id=branch_id)
        updated = v.resolve(
            version=version,
            resolved_by=resolved_by,
            resolved_note=resolved_note,
        )
        return self._repo.update(updated, expected_version=version)
