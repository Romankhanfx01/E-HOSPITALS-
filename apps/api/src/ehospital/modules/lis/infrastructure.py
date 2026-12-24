"""PostgreSQL repository for the laboratory catalogue (Phase 3.1)."""

from __future__ import annotations

import json
from datetime import date
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import CursorResult, Row
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError

from .domain import (
    CatalogueStatus,
    ImportStatus,
    LabCatalogueImport,
    LabCategory,
    LabParameter,
    LabProfile,
    LabTest,
    ParameterDataType,
    ProfileCategory,
    ReferenceRange,
)
from .ports import LabCatalogueRepository

_TEST_COLUMNS = (
    "lab_test_id, hospital_id, code, name, category, specimen_type, department_id, "
    "loinc_code, specimen_quantity, container, preparation_instructions, "
    "expected_tat_minutes, service_id, status, created_at, updated_at, version"
)
_PROFILE_COLUMNS = (
    "lab_profile_id, hospital_id, code, name, category, department_id, loinc_code, "
    "specimen_type, service_id, status, created_at, updated_at, version"
)
_PARAMETER_COLUMNS = (
    "parameter_id, lab_test_id, code, name, data_type, unit, decimal_precision, "
    "status, created_at, updated_at, version"
)
_RANGE_COLUMNS = (
    "reference_range_id, parameter_id, age_min_days, age_max_days, sex, low_value, high_value, "
    "critical_low, critical_high, effective_from, effective_to, created_at, updated_at, version"
)
_IMPORT_COLUMNS = (
    "import_id, hospital_id, department_id, source_label, payload, status, staged_by, staged_at, "
    "approved_by, approved_at, approval_note, created_at, updated_at, version"
)


class PgLabCatalogueRepository(LabCatalogueRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_test(row: Row[Any]) -> LabTest:
        m = row._mapping
        return LabTest(
            id=UUID(str(m["lab_test_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            code=str(m["code"]),
            name=str(m["name"]),
            category=LabCategory(str(m["category"])),
            specimen_type=m["specimen_type"],
            department_id=UUID(str(m["department_id"])) if m["department_id"] else None,
            loinc_code=m["loinc_code"],
            specimen_quantity=m["specimen_quantity"],
            container=m["container"],
            preparation_instructions=m["preparation_instructions"],
            expected_tat_minutes=m["expected_tat_minutes"],
            service_id=UUID(str(m["service_id"])) if m["service_id"] else None,
            status=CatalogueStatus(str(m["status"])),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
            version=int(m["version"]),
        )

    @staticmethod
    def _to_profile(row: Row[Any]) -> LabProfile:
        m = row._mapping
        return LabProfile(
            id=UUID(str(m["lab_profile_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            code=str(m["code"]),
            name=str(m["name"]),
            category=ProfileCategory(str(m["category"])),
            department_id=UUID(str(m["department_id"])) if m["department_id"] else None,
            loinc_code=m["loinc_code"],
            specimen_type=m["specimen_type"],
            service_id=UUID(str(m["service_id"])) if m["service_id"] else None,
            status=CatalogueStatus(str(m["status"])),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
            version=int(m["version"]),
        )

    @staticmethod
    def _to_parameter(row: Row[Any]) -> LabParameter:
        m = row._mapping
        return LabParameter(
            id=UUID(str(m["parameter_id"])),
            lab_test_id=UUID(str(m["lab_test_id"])),
            code=str(m["code"]),
            name=str(m["name"]),
            data_type=ParameterDataType(str(m["data_type"])),
            unit=m["unit"],
            decimal_precision=m["decimal_precision"],
            status=CatalogueStatus(str(m["status"])),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
            version=int(m["version"]),
        )

    @staticmethod
    def _to_range(row: Row[Any]) -> ReferenceRange:
        m = row._mapping
        return ReferenceRange(
            id=UUID(str(m["reference_range_id"])),
            parameter_id=UUID(str(m["parameter_id"])),
            age_min_days=m["age_min_days"],
            age_max_days=m["age_max_days"],
            sex=m["sex"],
            low_value=m["low_value"],
            high_value=m["high_value"],
            critical_low=m["critical_low"],
            critical_high=m["critical_high"],
            effective_from=m["effective_from"],
            effective_to=m["effective_to"],
            created_at=m["created_at"],
            updated_at=m["updated_at"],
            version=int(m["version"]),
        )

    @staticmethod
    def _to_import(row: Row[Any]) -> LabCatalogueImport:
        m = row._mapping
        return LabCatalogueImport(
            id=UUID(str(m["import_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            department_id=UUID(str(m["department_id"])),
            source_label=str(m["source_label"]),
            payload=list(m["payload"]),
            status=ImportStatus(str(m["status"])),
            staged_by=UUID(str(m["staged_by"])),
            staged_at=m["staged_at"],
            approved_by=UUID(str(m["approved_by"])) if m["approved_by"] else None,
            approved_at=m["approved_at"],
            approval_note=m["approval_note"],
            created_at=m["created_at"],
            updated_at=m["updated_at"],
            version=int(m["version"]),
        )

    def department_exists(self, hospital_id: UUID, department_id: UUID) -> bool:
        row = self._session.execute(
            text("SELECT 1 FROM ehospital.departments WHERE hospital_id=:h AND department_id=:d"),
            {"h": hospital_id, "d": department_id},
        ).first()
        return row is not None

    def department_head(self, hospital_id: UUID, department_id: UUID) -> UUID | None:
        row = self._session.execute(
            text(
                "SELECT head_user_id FROM ehospital.departments "
                "WHERE hospital_id=:h AND department_id=:d"
            ),
            {"h": hospital_id, "d": department_id},
        ).first()
        return UUID(str(row[0])) if row and row[0] is not None else None

    def service_exists(self, hospital_id: UUID, service_id: UUID) -> bool:
        row = self._session.execute(
            text("SELECT 1 FROM ehospital.service_catalog WHERE hospital_id=:h AND service_id=:s"),
            {"h": hospital_id, "s": service_id},
        ).first()
        return row is not None

    def get_test(self, lab_test_id: UUID) -> LabTest | None:
        row = self._session.execute(
            text(f"SELECT {_TEST_COLUMNS} FROM ehospital.lab_tests WHERE lab_test_id=:id"),  # nosec B608 - static column list; bound params
            {"id": lab_test_id},
        ).first()
        return self._to_test(row) if row else None

    def get_test_by_code(self, hospital_id: UUID, code: str) -> LabTest | None:
        row = self._session.execute(
            text(
                f"SELECT {_TEST_COLUMNS} FROM ehospital.lab_tests "  # nosec B608 - static column list; bound params
                "WHERE hospital_id=:h AND code=:code"
            ),
            {"h": hospital_id, "code": code},
        ).first()
        return self._to_test(row) if row else None

    def list_tests(
        self,
        hospital_id: UUID,
        *,
        query: str | None = None,
        status: str | None = None,
        category: str | None = None,
    ) -> list[LabTest]:
        rows = self._session.execute(
            text(
                f"SELECT {_TEST_COLUMNS} FROM ehospital.lab_tests "  # nosec B608 - static column list; bound params
                "WHERE hospital_id=:h "
                "AND (CAST(:query AS text) IS NULL OR code ILIKE :like OR name ILIKE :like) "
                "AND (CAST(:status AS text) IS NULL OR status=:status) "
                "AND (CAST(:category AS text) IS NULL OR category=:category) "
                "ORDER BY code"
            ),
            {
                "h": hospital_id,
                "query": query,
                "like": f"%{query}%" if query else None,
                "status": status.upper() if status else None,
                "category": category.upper() if category else None,
            },
        ).all()
        return [self._to_test(r) for r in rows]

    def add_test(self, test: LabTest) -> None:
        try:
            self._session.execute(
                text(
                    "INSERT INTO ehospital.lab_tests "
                    "(lab_test_id,hospital_id,code,name,category,specimen_type,department_id,"
                    "loinc_code,specimen_quantity,container,preparation_instructions,"
                    "expected_tat_minutes,service_id,status,created_at,updated_at,version) "
                    "VALUES (:id,:hospital_id,:code,:name,:category,:specimen_type,:department_id,"
                    ":loinc_code,:specimen_quantity,:container,:preparation_instructions,"
                    ":expected_tat_minutes,:service_id,:status,:created_at,:updated_at,:version)"
                ),
                self._test_params(test),
            )
        except IntegrityError as exc:
            raise ConflictError("Lab test code already exists or references are invalid") from exc

    def save_test(self, test: LabTest, *, expected_version: int) -> None:
        params = self._test_params(test)
        params["expected_version"] = expected_version
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    "UPDATE ehospital.lab_tests SET "
                    "name=:name,category=:category,specimen_type=:specimen_type,"
                    "loinc_code=:loinc_code,specimen_quantity=:specimen_quantity,"
                    "container=:container,preparation_instructions=:preparation_instructions,"
                    "expected_tat_minutes=:expected_tat_minutes,service_id=:service_id,"
                    "status=:status,updated_at=:updated_at,version=:version "
                    "WHERE lab_test_id=:id AND hospital_id=:hospital_id "
                    "AND version=:expected_version"
                ),
                params,
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Lab test was modified concurrently; retry")

    @staticmethod
    def _test_params(test: LabTest) -> dict[str, Any]:
        return {
            "id": test.id,
            "hospital_id": test.hospital_id,
            "code": test.code,
            "name": test.name,
            "category": test.category.value,
            "specimen_type": test.specimen_type,
            "department_id": test.department_id,
            "loinc_code": test.loinc_code,
            "specimen_quantity": test.specimen_quantity,
            "container": test.container,
            "preparation_instructions": test.preparation_instructions,
            "expected_tat_minutes": test.expected_tat_minutes,
            "service_id": test.service_id,
            "status": test.status.value,
            "created_at": test.created_at,
            "updated_at": test.updated_at,
            "version": test.version,
        }

    def get_profile(self, lab_profile_id: UUID) -> LabProfile | None:
        row = self._session.execute(
            text(f"SELECT {_PROFILE_COLUMNS} FROM ehospital.lab_profiles WHERE lab_profile_id=:id"),  # nosec B608 - static column list; bound params
            {"id": lab_profile_id},
        ).first()
        return self._to_profile(row) if row else None

    def get_profile_by_code(self, hospital_id: UUID, code: str) -> LabProfile | None:
        row = self._session.execute(
            text(
                f"SELECT {_PROFILE_COLUMNS} FROM ehospital.lab_profiles "  # nosec B608 - static column list; bound params
                "WHERE hospital_id=:h AND code=:code"
            ),
            {"h": hospital_id, "code": code},
        ).first()
        return self._to_profile(row) if row else None

    def list_profiles(
        self,
        hospital_id: UUID,
        *,
        query: str | None = None,
        status: str | None = None,
    ) -> list[LabProfile]:
        rows = self._session.execute(
            text(
                f"SELECT {_PROFILE_COLUMNS} FROM ehospital.lab_profiles "  # nosec B608 - static column list; bound params
                "WHERE hospital_id=:h "
                "AND (CAST(:query AS text) IS NULL OR code ILIKE :like OR name ILIKE :like) "
                "AND (CAST(:status AS text) IS NULL OR status=:status) "
                "ORDER BY code"
            ),
            {
                "h": hospital_id,
                "query": query,
                "like": f"%{query}%" if query else None,
                "status": status.upper() if status else None,
            },
        ).all()
        return [self._to_profile(r) for r in rows]

    def add_profile(self, profile: LabProfile, test_ids: list[UUID]) -> None:
        try:
            self._session.execute(
                text(
                    "INSERT INTO ehospital.lab_profiles "
                    "(lab_profile_id,hospital_id,code,name,category,department_id,loinc_code,"
                    "specimen_type,service_id,status,created_at,updated_at,version) "
                    "VALUES (:id,:hospital_id,:code,:name,:category,:department_id,:loinc_code,"
                    ":specimen_type,:service_id,:status,:created_at,:updated_at,:version)"
                ),
                self._profile_params(profile),
            )
            self._replace_profile_items(profile, test_ids)
        except IntegrityError as exc:
            raise ConflictError(
                "Lab profile code already exists or references are invalid"
            ) from exc

    def save_profile(
        self,
        profile: LabProfile,
        *,
        expected_version: int,
        test_ids: list[UUID] | None = None,
    ) -> None:
        params = self._profile_params(profile)
        params["expected_version"] = expected_version
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    "UPDATE ehospital.lab_profiles SET "
                    "name=:name,category=:category,loinc_code=:loinc_code,"
                    "specimen_type=:specimen_type,service_id=:service_id,status=:status,"
                    "updated_at=:updated_at,version=:version "
                    "WHERE lab_profile_id=:id AND hospital_id=:hospital_id "
                    "AND version=:expected_version"
                ),
                params,
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Lab profile was modified concurrently; retry")
        if test_ids is not None:
            self._replace_profile_items(profile, test_ids)

    @staticmethod
    def _profile_params(profile: LabProfile) -> dict[str, Any]:
        return {
            "id": profile.id,
            "hospital_id": profile.hospital_id,
            "code": profile.code,
            "name": profile.name,
            "category": profile.category.value,
            "department_id": profile.department_id,
            "loinc_code": profile.loinc_code,
            "specimen_type": profile.specimen_type,
            "service_id": profile.service_id,
            "status": profile.status.value,
            "created_at": profile.created_at,
            "updated_at": profile.updated_at,
            "version": profile.version,
        }

    def _replace_profile_items(self, profile: LabProfile, test_ids: list[UUID]) -> None:
        self._session.execute(
            text("DELETE FROM ehospital.lab_profile_items WHERE lab_profile_id=:id"),
            {"id": profile.id},
        )
        for position, test_id in enumerate(test_ids):
            try:
                self._session.execute(
                    text(
                        "INSERT INTO ehospital.lab_profile_items "
                        "(hospital_id,lab_profile_id,lab_test_id,position) "
                        "VALUES (:h,:profile,:test,:position)"
                    ),
                    {
                        "h": profile.hospital_id,
                        "profile": profile.id,
                        "test": test_id,
                        "position": position,
                    },
                )
            except IntegrityError as exc:
                raise ConflictError(
                    "Profile item test not found in hospital or duplicated"
                ) from exc

    def get_parameter(self, parameter_id: UUID) -> LabParameter | None:
        row = self._session.execute(
            text(
                f"SELECT {_PARAMETER_COLUMNS} FROM ehospital.lab_parameters "  # nosec B608 - static column list; bound params
                "WHERE parameter_id=:id"
            ),
            {"id": parameter_id},
        ).first()
        return self._to_parameter(row) if row else None

    def get_parameter_by_code(self, lab_test_id: UUID, code: str) -> LabParameter | None:
        row = self._session.execute(
            text(
                f"SELECT {_PARAMETER_COLUMNS} FROM ehospital.lab_parameters "  # nosec B608 - static column list; bound params
                "WHERE lab_test_id=:test AND code=:code"
            ),
            {"test": lab_test_id, "code": code},
        ).first()
        return self._to_parameter(row) if row else None

    def list_parameters(
        self, hospital_id: UUID, *, lab_test_id: UUID | None = None
    ) -> list[LabParameter]:
        rows = self._session.execute(
            text(
                f"SELECT p.{', p.'.join(_PARAMETER_COLUMNS.split(', '))} "  # nosec B608 - static column list; bound params
                "FROM ehospital.lab_parameters p "
                "JOIN ehospital.lab_tests t ON t.lab_test_id = p.lab_test_id "
                "WHERE t.hospital_id=:h "
                "AND (CAST(:test AS uuid) IS NULL OR p.lab_test_id=CAST(:test AS uuid)) "
                "ORDER BY t.code, p.code"
            ),
            {"h": hospital_id, "test": lab_test_id},
        ).all()
        return [self._to_parameter(r) for r in rows]

    def update_parameter(self, parameter: LabParameter) -> None:
        try:
            self._session.execute(
                text(
                    "UPDATE ehospital.lab_parameters "
                    "SET delta_check_pct = :delta, version = :version, updated_at = :updated_at "
                    "WHERE parameter_id = :id"
                ),
                {
                    "delta": parameter.delta_check_pct,
                    "version": parameter.version,
                    "updated_at": parameter.updated_at,
                    "id": parameter.id,
                },
            )
        except IntegrityError as exc:
            raise ConflictError("Parameter code already exists for this lab test") from exc

    def add_parameter(self, parameter: LabParameter) -> None:
        try:
            self._session.execute(
                text(
                    "INSERT INTO ehospital.lab_parameters "
                    "(parameter_id,lab_test_id,code,name,data_type,unit,decimal_precision,"
                    "status,created_at,updated_at,version) "
                    "VALUES (:id,:lab_test_id,:code,:name,:data_type,:unit,:decimal_precision,"
                    ":status,:created_at,:updated_at,:version)"
                ),
                {
                    "id": parameter.id,
                    "lab_test_id": parameter.lab_test_id,
                    "code": parameter.code,
                    "name": parameter.name,
                    "data_type": parameter.data_type.value,
                    "unit": parameter.unit,
                    "decimal_precision": parameter.decimal_precision,
                    "status": parameter.status.value,
                    "created_at": parameter.created_at,
                    "updated_at": parameter.updated_at,
                    "version": parameter.version,
                },
            )
        except IntegrityError as exc:
            raise ConflictError("Parameter code already exists for this lab test") from exc

    def list_ranges(self, parameter_id: UUID) -> list[ReferenceRange]:
        rows = self._session.execute(
            text(
                f"SELECT {_RANGE_COLUMNS} FROM ehospital.reference_ranges "  # nosec B608 - static column list; bound params
                "WHERE parameter_id=:p ORDER BY effective_from DESC, effective_to DESC NULLS FIRST"
            ),
            {"p": parameter_id},
        ).all()
        return [self._to_range(r) for r in rows]

    def close_active_range(
        self,
        parameter_id: UUID,
        *,
        effective_to: date,
        age_min_days: int | None,
        age_max_days: int | None,
        sex: str | None,
    ) -> None:
        self._session.execute(
            text(
                "UPDATE ehospital.reference_ranges "
                "SET effective_to=:effective_to, updated_at=now(), version=version+1 "
                "WHERE parameter_id=:p AND effective_to IS NULL "
                "AND age_min_days IS NOT DISTINCT FROM :age_min "
                "AND age_max_days IS NOT DISTINCT FROM :age_max "
                "AND sex IS NOT DISTINCT FROM :sex"
            ),
            {
                "p": parameter_id,
                "effective_to": effective_to,
                "age_min": age_min_days,
                "age_max": age_max_days,
                "sex": sex,
            },
        )

    def add_reference_range(self, reference_range: ReferenceRange) -> None:
        try:
            self._session.execute(
                text(
                    "INSERT INTO ehospital.reference_ranges "
                    "(reference_range_id,parameter_id,age_min_days,age_max_days,sex,low_value,"
                    "high_value,critical_low,critical_high,effective_from,effective_to,"
                    "created_at,updated_at,version) "
                    "VALUES (:id,:parameter_id,:age_min_days,:age_max_days,:sex,:low_value,"
                    ":high_value,:critical_low,:critical_high,:effective_from,:effective_to,"
                    ":created_at,:updated_at,:version)"
                ),
                {
                    "id": reference_range.id,
                    "parameter_id": reference_range.parameter_id,
                    "age_min_days": reference_range.age_min_days,
                    "age_max_days": reference_range.age_max_days,
                    "sex": reference_range.sex,
                    "low_value": reference_range.low_value,
                    "high_value": reference_range.high_value,
                    "critical_low": reference_range.critical_low,
                    "critical_high": reference_range.critical_high,
                    "effective_from": reference_range.effective_from,
                    "effective_to": reference_range.effective_to,
                    "created_at": reference_range.created_at,
                    "updated_at": reference_range.updated_at,
                    "version": reference_range.version,
                },
            )
        except IntegrityError as exc:
            raise ConflictError("Overlapping active reference range for this age/sex band") from exc

    def stage_import(self, import_record: LabCatalogueImport) -> None:
        try:
            self._session.execute(
                text(
                    "INSERT INTO ehospital.lab_catalogue_imports "
                    "(import_id,hospital_id,department_id,source_label,payload,status,staged_by,"
                    "staged_at,approved_by,approved_at,approval_note,"
                    "created_at,updated_at,version) "
                    "VALUES (:id,:hospital_id,:department_id,:source_label,:payload,:status,"
                    ":staged_by,:staged_at,:approved_by,:approved_at,:approval_note,"
                    ":created_at,:updated_at,:version)"
                ),
                self._import_params(import_record),
            )
        except IntegrityError as exc:
            raise ConflictError("Staged import could not be recorded") from exc

    def get_import(self, import_id: UUID, hospital_id: UUID) -> LabCatalogueImport | None:
        row = self._session.execute(
            text(
                f"SELECT {_IMPORT_COLUMNS} FROM ehospital.lab_catalogue_imports "  # nosec B608 - static column list; bound params
                "WHERE import_id=:id AND hospital_id=:h"
            ),
            {"id": import_id, "h": hospital_id},
        ).first()
        return self._to_import(row) if row else None

    def list_imports(self, hospital_id: UUID) -> list[LabCatalogueImport]:
        rows = self._session.execute(
            text(
                f"SELECT {_IMPORT_COLUMNS} FROM ehospital.lab_catalogue_imports "  # nosec B608 - static column list; bound params
                "WHERE hospital_id=:h ORDER BY staged_at DESC, import_id DESC"
            ),
            {"h": hospital_id},
        ).all()
        return [self._to_import(r) for r in rows]

    def save_import(self, import_record: LabCatalogueImport, *, expected_version: int) -> None:
        params = self._import_params(import_record)
        params["expected_version"] = expected_version
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    "UPDATE ehospital.lab_catalogue_imports SET "
                    "status=:status,approved_by=:approved_by,approved_at=:approved_at,"
                    "approval_note=:approval_note,updated_at=:updated_at,version=:version "
                    "WHERE import_id=:id AND hospital_id=:hospital_id AND version=:expected_version"
                ),
                params,
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Staged import was modified concurrently; retry")

    @staticmethod
    def _import_params(import_record: LabCatalogueImport) -> dict[str, Any]:
        return {
            "id": import_record.id,
            "hospital_id": import_record.hospital_id,
            "department_id": import_record.department_id,
            "source_label": import_record.source_label,
            "payload": json.dumps(import_record.payload),
            "status": import_record.status.value,
            "staged_by": import_record.staged_by,
            "staged_at": import_record.staged_at,
            "approved_by": import_record.approved_by,
            "approved_at": import_record.approved_at,
            "approval_note": import_record.approval_note,
            "created_at": import_record.created_at,
            "updated_at": import_record.updated_at,
            "version": import_record.version,
        }
