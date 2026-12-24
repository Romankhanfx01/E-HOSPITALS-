"""Medicine catalogue domain (Phase 2.4; no dispensing or stock)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.modules.organization.domain.branch import normalize_code


class MedicineStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


@dataclass(slots=True)
class Medicine:
    id: UUID
    hospital_id: UUID
    code: str
    generic_name: str
    brand_name: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    active_ingredient: str | None = None
    unit: str = "UNIT"
    status: MedicineStatus = MedicineStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    version: int = 1

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        code: str,
        generic_name: str,
        brand_name: str | None,
        strength: str | None,
        dosage_form: str | None,
        unit: str,
        active_ingredient: str,
    ) -> Medicine:
        generic = generic_name.strip()
        clean_unit = unit.strip().upper()
        ingredient = active_ingredient.strip().lower()
        if not generic or len(generic) > 180:
            raise ValueError("generic_name is required and at most 180 characters")
        if not clean_unit or len(clean_unit) > 40:
            raise ValueError("unit is required and at most 40 characters")
        if not ingredient or len(ingredient) > 180:
            raise ValueError("active_ingredient is required and at most 180 characters")
        return cls(
            uuid4(),
            hospital_id,
            normalize_code(code, "medicine code"),
            generic,
            brand_name.strip() if brand_name and brand_name.strip() else None,
            strength.strip() if strength and strength.strip() else None,
            dosage_form.strip() if dosage_form and dosage_form.strip() else None,
            ingredient,
            clean_unit,
        )

    def update(
        self,
        *,
        generic_name: str,
        brand_name: str | None,
        strength: str | None,
        dosage_form: str | None,
        unit: str,
        active_ingredient: str | None = None,
    ) -> None:
        replacement = Medicine.create(
            hospital_id=self.hospital_id,
            code=self.code,
            generic_name=generic_name,
            brand_name=brand_name,
            strength=strength,
            dosage_form=dosage_form,
            unit=unit,
            active_ingredient=active_ingredient or self.active_ingredient or "",
        )
        self.generic_name, self.brand_name, self.strength = (
            replacement.generic_name,
            replacement.brand_name,
            replacement.strength,
        )
        self.dosage_form, self.active_ingredient, self.unit, self.updated_at = (
            replacement.dosage_form,
            replacement.active_ingredient,
            replacement.unit,
            datetime.now(UTC),
        )
        self.version += 1

    def deactivate(self) -> None:
        self.status = MedicineStatus.INACTIVE
        self.updated_at = datetime.now(UTC)
        self.version += 1
