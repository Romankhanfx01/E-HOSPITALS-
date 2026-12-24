from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import CursorResult, Row
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError

from .domain import Medicine, MedicineStatus
from .ports import MedicineRepository


class PgMedicineRepository(MedicineRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Medicine:
        m = row._mapping
        return Medicine(
            id=UUID(str(m["medicine_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            code=str(m["code"]),
            generic_name=str(m["generic_name"]),
            brand_name=m["brand_name"],
            strength=m["strength"],
            dosage_form=m["dosage_form"],
            active_ingredient=m["active_ingredient"],
            unit=str(m["unit"]),
            status=MedicineStatus(str(m["status"])),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
            version=int(m["version"]),
        )

    def add(self, m: Medicine) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.medicines (medicine_id,hospital_id,code,generic_name,brand_name,strength,dosage_form,active_ingredient,unit,status,created_at,updated_at,version) VALUES (:id,:hospital_id,:code,:generic_name,:brand_name,:strength,:dosage_form,:active_ingredient,:unit,:status,:created_at,:updated_at,:version)"  # noqa: E501
            ),
            {
                "id": m.id,
                "hospital_id": m.hospital_id,
                "code": m.code,
                "generic_name": m.generic_name,
                "brand_name": m.brand_name,
                "strength": m.strength,
                "dosage_form": m.dosage_form,
                "active_ingredient": m.active_ingredient,
                "unit": m.unit,
                "status": m.status.value,
                "created_at": m.created_at,
                "updated_at": m.updated_at,
                "version": m.version,
            },
        )

    def get(self, medicine_id: UUID) -> Medicine | None:
        row = self._session.execute(
            text(
                "SELECT medicine_id,hospital_id,code,generic_name,brand_name,strength,dosage_form,active_ingredient,unit,status,created_at,updated_at,version FROM ehospital.medicines WHERE medicine_id=:id"  # noqa: E501
            ),
            {"id": medicine_id},
        ).first()
        return self._to_domain(row) if row else None

    def get_by_code(self, hospital_id: UUID, code: str) -> Medicine | None:
        row = self._session.execute(
            text(
                "SELECT medicine_id,hospital_id,code,generic_name,brand_name,strength,dosage_form,active_ingredient,unit,status,created_at,updated_at,version FROM ehospital.medicines WHERE hospital_id=:hospital_id AND code=:code"  # noqa: E501
            ),
            {"hospital_id": hospital_id, "code": code},
        ).first()
        return self._to_domain(row) if row else None

    def list_by_scope(
        self,
        hospital_id: UUID,
        *,
        branch_id: UUID | None = None,
        query: str | None = None,
        status: str | None = None,
    ) -> list[Medicine]:
        rowset = self._session.execute(
            text(
                "SELECT DISTINCT m.medicine_id,m.hospital_id,m.code,m.generic_name,m.brand_name,m.strength,m.dosage_form,m.active_ingredient,m.unit,m.status,m.created_at,m.updated_at,m.version FROM ehospital.medicines m LEFT JOIN ehospital.medicine_branch_scope s ON s.medicine_id=m.medicine_id WHERE m.hospital_id=:hospital_id AND (CAST(:branch_id AS uuid) IS NULL OR s.branch_id=CAST(:branch_id AS uuid) OR NOT EXISTS (SELECT 1 FROM ehospital.medicine_branch_scope b WHERE b.medicine_id=m.medicine_id)) AND (CAST(:query AS text) IS NULL OR m.code ILIKE :like OR m.generic_name ILIKE :like OR COALESCE(m.brand_name,'') ILIKE :like) AND (CAST(:status AS text) IS NULL OR m.status=:status) ORDER BY m.code"  # noqa: E501
            ),
            {
                "hospital_id": hospital_id,
                "branch_id": str(branch_id) if branch_id else None,
                "query": query,
                "like": f"%{query}%" if query else None,
                "status": status.upper() if status else None,
            },
        ).all()
        return [self._to_domain(r) for r in rowset]

    def save(self, m: Medicine, *, expected_version: int) -> None:
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    "UPDATE ehospital.medicines SET generic_name=:generic_name,brand_name=:brand_name,strength=:strength,dosage_form=:dosage_form,active_ingredient=:active_ingredient,unit=:unit,status=:status,updated_at=:updated_at,version=:version WHERE medicine_id=:id AND hospital_id=:hospital_id AND version=:expected_version"  # noqa: E501
                ),
                {
                    "id": m.id,
                    "hospital_id": m.hospital_id,
                    "generic_name": m.generic_name,
                    "brand_name": m.brand_name,
                    "strength": m.strength,
                    "dosage_form": m.dosage_form,
                    "active_ingredient": m.active_ingredient,
                    "unit": m.unit,
                    "status": m.status.value,
                    "updated_at": m.updated_at,
                    "version": m.version,
                    "expected_version": expected_version,
                },
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Medicine was modified concurrently; retry")
