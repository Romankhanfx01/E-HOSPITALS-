from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.errors import ConflictError, NotFoundError
from ehospital.modules.organization.application.services.base import AuditedService
from ehospital.shared.audit import AuditWriter

from .domain import Medicine
from .ports import MedicineRepository


@dataclass(frozen=True, slots=True)
class CreateMedicine:
    code: str
    generic_name: str
    brand_name: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    unit: str = "UNIT"
    active_ingredient: str = ""


@dataclass(frozen=True, slots=True)
class UpdateMedicine:
    medicine_id: UUID
    generic_name: str
    brand_name: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    unit: str = "UNIT"
    active_ingredient: str | None = None
    expected_version: int = 1


class MedicineCatalogueService(AuditedService):
    def __init__(self, repo: MedicineRepository, audit_writer: AuditWriter | None = None) -> None:
        super().__init__(audit_writer)
        self._repo = repo

    def list(
        self,
        actor: ActingUser,
        *,
        branch_id: UUID | None = None,
        query: str | None = None,
        status: str | None = None,
    ) -> Sequence[Medicine]:
        self.require(actor, "medicine:read")
        if branch_id is not None and branch_id != actor.branch_id:
            raise NotFoundError("Branch not found")
        return self._repo.list_by_scope(
            actor.hospital_id, branch_id=branch_id, query=query, status=status
        )

    def create(self, cmd: CreateMedicine, actor: ActingUser) -> Medicine:
        self.require(actor, "medicine:manage")
        medicine = Medicine.create(
            hospital_id=actor.hospital_id,
            code=cmd.code,
            generic_name=cmd.generic_name,
            brand_name=cmd.brand_name,
            strength=cmd.strength,
            dosage_form=cmd.dosage_form,
            unit=cmd.unit,
            active_ingredient=cmd.active_ingredient,
        )
        if self._repo.get_by_code(actor.hospital_id, medicine.code):
            raise ConflictError("Medicine code already exists")
        self._repo.add(medicine)
        self.audit(
            actor, "medicine:create", "medicines", medicine.id, after=self._as_dict(medicine)
        )
        return medicine

    def update(self, cmd: UpdateMedicine, actor: ActingUser) -> Medicine:
        self.require(actor, "medicine:manage")
        medicine = self._repo.get(cmd.medicine_id)
        if medicine is None or medicine.hospital_id != actor.hospital_id:
            raise NotFoundError("Medicine not found")
        before = self._as_dict(medicine)
        if cmd.expected_version != medicine.version:
            raise ConflictError("Medicine was modified concurrently; retry")
        medicine.update(
            generic_name=cmd.generic_name,
            brand_name=cmd.brand_name,
            strength=cmd.strength,
            dosage_form=cmd.dosage_form,
            unit=cmd.unit,
            active_ingredient=cmd.active_ingredient,
        )  # noqa: E501
        self._repo.save(medicine, expected_version=cmd.expected_version)
        self.audit(
            actor,
            "medicine:update",
            "medicines",
            medicine.id,
            before=before,
            after=self._as_dict(medicine),
        )
        return medicine

    def deactivate(self, medicine_id: UUID, actor: ActingUser) -> Medicine:
        self.require(actor, "medicine:manage")
        medicine = self._repo.get(medicine_id)
        if medicine is None or medicine.hospital_id != actor.hospital_id:
            raise NotFoundError("Medicine not found")
        before = self._as_dict(medicine)
        expected_version = medicine.version
        medicine.deactivate()
        self._repo.save(medicine, expected_version=expected_version)
        self.audit(
            actor,
            "medicine:deactivate",
            "medicines",
            medicine.id,
            before=before,
            after=self._as_dict(medicine),
        )
        return medicine

    @staticmethod
    def _as_dict(m: Medicine) -> dict[str, object]:
        return {
            "code": m.code,
            "generic_name": m.generic_name,
            "brand_name": m.brand_name,
            "strength": m.strength,
            "dosage_form": m.dosage_form,
            "unit": m.unit,
            "active_ingredient": m.active_ingredient,
            "status": m.status.value,
        }
