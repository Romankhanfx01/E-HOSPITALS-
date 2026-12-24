"""Application service for the laboratory catalogue (Phase 3.1, LAB-001)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.modules.organization.application.services.base import AuditedService
from ehospital.shared.audit import AuditWriter

from .domain import (
    LabCatalogueImport,
    LabParameter,
    LabProfile,
    LabTest,
    ReferenceRange,
)
from .ports import LabCatalogueRepository


@dataclass(frozen=True, slots=True)
class CreateLabTest:
    code: str
    name: str
    category: str = "BIOCHEMISTRY"
    specimen_type: str | None = None
    department_id: UUID | None = None
    loinc_code: str | None = None
    specimen_quantity: str | None = None
    container: str | None = None
    preparation_instructions: str | None = None
    expected_tat_minutes: int | None = None
    service_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class UpdateLabTest:
    lab_test_id: UUID
    expected_version: int
    name: str | None = None
    category: str | None = None
    specimen_type: str | None = None
    loinc_code: str | None = None
    specimen_quantity: str | None = None
    container: str | None = None
    preparation_instructions: str | None = None
    expected_tat_minutes: int | None = None


@dataclass(frozen=True, slots=True)
class CreateLabProfile:
    code: str
    name: str
    category: str = "PANEL"
    department_id: UUID | None = None
    loinc_code: str | None = None
    specimen_type: str | None = None
    service_id: UUID | None = None
    test_ids: tuple[UUID, ...] = ()


@dataclass(frozen=True, slots=True)
class UpdateLabProfile:
    lab_profile_id: UUID
    expected_version: int
    name: str | None = None
    category: str | None = None
    loinc_code: str | None = None
    specimen_type: str | None = None
    test_ids: tuple[UUID, ...] | None = None


@dataclass(frozen=True, slots=True)
class CreateLabParameter:
    lab_test_id: UUID
    code: str
    name: str
    data_type: str = "NUMERIC"
    unit: str | None = None
    decimal_precision: int | None = None
    delta_check_pct: float | None = None


@dataclass(frozen=True, slots=True)
class UpdateLabParameter:
    parameter_id: UUID
    delta_check_pct: float | None


@dataclass(frozen=True, slots=True)
class CreateReferenceRange:
    parameter_id: UUID
    effective_from: date
    effective_to: date | None = None
    age_min_days: int | None = None
    age_max_days: int | None = None
    sex: str | None = None
    low_value: float | None = None
    high_value: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None


@dataclass(frozen=True, slots=True)
class StageLabImport:
    department_id: UUID
    source_label: str
    payload: list[dict[str, Any]]


class LabCatalogueService(AuditedService):
    def __init__(
        self, repo: LabCatalogueRepository, audit_writer: AuditWriter | None = None
    ) -> None:
        super().__init__(audit_writer)
        self._repo = repo

    # --- Read operations -------------------------------------------------
    def list_tests(
        self,
        actor: ActingUser,
        *,
        query: str | None = None,
        status: str | None = None,
        category: str | None = None,
    ) -> Sequence[LabTest]:
        self.require(actor, "lab:catalogue_read")
        return self._repo.list_tests(
            actor.hospital_id, query=query, status=status, category=category
        )

    def list_profiles(
        self, actor: ActingUser, *, query: str | None = None, status: str | None = None
    ) -> Sequence[LabProfile]:
        self.require(actor, "lab:catalogue_read")
        return self._repo.list_profiles(actor.hospital_id, query=query, status=status)

    def list_parameters(
        self, actor: ActingUser, *, lab_test_id: UUID | None = None
    ) -> Sequence[LabParameter]:  # noqa: E501
        self.require(actor, "lab:catalogue_read")
        if lab_test_id is not None:
            self._must_test(actor.hospital_id, lab_test_id)
        return self._repo.list_parameters(actor.hospital_id, lab_test_id=lab_test_id)

    def effective_ranges(
        self,
        actor: ActingUser,
        *,
        parameter_id: UUID,
        on_date: date,
        age_days: int | None = None,
        sex: str | None = None,
    ) -> Sequence[ReferenceRange]:
        self.require(actor, "lab:catalogue_read")
        self._must_parameter(actor.hospital_id, parameter_id)
        return [
            r
            for r in self._repo.list_ranges(parameter_id)
            if r.matches(on_date=on_date, age_days=age_days, sex=sex)
        ]

    def list_imports(self, actor: ActingUser) -> Sequence[LabCatalogueImport]:
        self.require(actor, "lab:catalogue_read")
        return self._repo.list_imports(actor.hospital_id)

    # --- Catalogue mutations ---------------------------------------------
    def create_test(self, cmd: CreateLabTest, actor: ActingUser) -> LabTest:
        self.require(actor, "lab:catalogue_manage")
        test = self._add_test(actor.hospital_id, cmd)
        self.audit(actor, "lab:test_create", "lab_tests", test.id, after=self._test_dict(test))
        return test

    def update_test(self, cmd: UpdateLabTest, actor: ActingUser) -> LabTest:
        self.require(actor, "lab:catalogue_manage")
        existing = self._must_test(actor.hospital_id, cmd.lab_test_id)
        if existing.version != cmd.expected_version:
            raise ConflictError("Lab test was modified concurrently; retry")
        before = self._test_dict(existing)
        changes = {
            k: v
            for k, v in {
                "name": cmd.name,
                "category": cmd.category,
                "specimen_type": cmd.specimen_type,
                "loinc_code": cmd.loinc_code,
                "specimen_quantity": cmd.specimen_quantity,
                "container": cmd.container,
                "preparation_instructions": cmd.preparation_instructions,
                "expected_tat_minutes": cmd.expected_tat_minutes,
            }.items()
            if v is not None
            or k
            in {
                "specimen_type",
                "loinc_code",
                "specimen_quantity",
                "container",
                "preparation_instructions",
            }  # noqa: E501
        }
        existing.update(**changes)
        self._repo.save_test(existing, expected_version=cmd.expected_version)
        self.audit(
            actor,
            "lab:test_update",
            "lab_tests",
            existing.id,
            before=before,
            after=self._test_dict(existing),
        )
        return existing

    def deactivate_test(self, lab_test_id: UUID, actor: ActingUser) -> LabTest:
        self.require(actor, "lab:catalogue_manage")
        existing = self._must_test(actor.hospital_id, lab_test_id)
        before = self._test_dict(existing)
        expected_version = existing.version
        existing.deactivate()
        self._repo.save_test(existing, expected_version=expected_version)
        self.audit(
            actor,
            "lab:test_deactivate",
            "lab_tests",
            existing.id,
            before=before,
            after=self._test_dict(existing),
        )
        return existing

    def create_profile(self, cmd: CreateLabProfile, actor: ActingUser) -> LabProfile:
        self.require(actor, "lab:catalogue_manage")
        profile = self._add_profile(actor.hospital_id, cmd)
        self.audit(
            actor,
            "lab:profile_create",
            "lab_profiles",
            profile.id,
            after=self._profile_dict(profile, cmd.test_ids),
        )
        return profile

    def update_profile(self, cmd: UpdateLabProfile, actor: ActingUser) -> LabProfile:
        self.require(actor, "lab:catalogue_manage")
        existing = self._must_profile(actor.hospital_id, cmd.lab_profile_id)
        if existing.version != cmd.expected_version:
            raise ConflictError("Lab profile was modified concurrently; retry")
        before = self._profile_dict(existing)
        changes = {
            k: v
            for k, v in {
                "name": cmd.name,
                "category": cmd.category,
                "loinc_code": cmd.loinc_code,
                "specimen_type": cmd.specimen_type,
            }.items()
            if v is not None or k in {"loinc_code", "specimen_type"}
        }
        existing.update(**changes)
        test_ids = (
            self._resolve_test_ids(actor.hospital_id, cmd.test_ids)
            if cmd.test_ids is not None
            else None
        )  # noqa: E501
        self._repo.save_profile(
            existing,
            expected_version=cmd.expected_version,
            test_ids=list(test_ids) if test_ids is not None else None,
        )
        self.audit(
            actor,
            "lab:profile_update",
            "lab_profiles",
            existing.id,
            before=before,
            after=self._profile_dict(existing, test_ids),
        )
        return existing

    def create_parameter(self, cmd: CreateLabParameter, actor: ActingUser) -> LabParameter:
        self.require(actor, "lab:catalogue_manage")
        parameter = self._add_parameter(actor.hospital_id, cmd)
        self.audit(
            actor,
            "lab:parameter_create",
            "lab_parameters",
            parameter.id,
            after=self._parameter_dict(parameter),
        )
        return parameter

    def update_parameter(self, cmd: UpdateLabParameter, actor: ActingUser) -> LabParameter:
        """Change a parameter's delta-check threshold, creating a new version (LAB-004)."""
        self.require(actor, "lab:catalogue_manage")
        existing = self._must_parameter(actor.hospital_id, cmd.parameter_id)
        updated = LabParameter.with_delta_check(existing, cmd.delta_check_pct)
        self._repo.update_parameter(updated)
        self.audit(
            actor,
            "lab:parameter_update",
            "lab_parameters",
            updated.id,
            before=self._parameter_dict(existing),
            after=self._parameter_dict(updated),
        )
        return updated

    def create_reference_range(
        self, cmd: CreateReferenceRange, actor: ActingUser
    ) -> ReferenceRange:
        self.require(actor, "lab:catalogue_manage")
        range_row = self._add_range(actor.hospital_id, cmd)
        self.audit(
            actor,
            "lab:range_create",
            "reference_ranges",
            range_row.id,
            after=self._range_dict(range_row),
        )
        return range_row

    # --- Staged imports with department-head sign-off ----------------------
    def stage_import(self, cmd: StageLabImport, actor: ActingUser) -> LabCatalogueImport:
        self.require(actor, "lab:catalogue_manage")
        self._must_department(actor.hospital_id, cmd.department_id)
        record = LabCatalogueImport.stage(
            hospital_id=actor.hospital_id,
            department_id=cmd.department_id,
            source_label=cmd.source_label,
            payload=cmd.payload,
            staged_by=actor.user_id,
        )
        self._repo.stage_import(record)
        self.audit(
            actor,
            "lab:import_stage",
            "lab_catalogue_imports",
            record.id,
            after={
                "department_id": str(record.department_id),
                "source_label": record.source_label,
                "entry_count": len(record.payload),
                "status": record.status.value,
            },
        )
        return record

    def approve_import(
        self, import_id: UUID, actor: ActingUser, *, approval_note: str, expected_version: int
    ) -> LabCatalogueImport:
        self.require(actor, "lab:catalogue_approve")
        record = self._must_import(actor.hospital_id, import_id)
        self._must_be_department_head(actor, record.department_id)
        before: dict[str, object] = {"status": record.status.value, "version": record.version}
        record.approve(
            actor_user_id=actor.user_id,
            approval_note=approval_note,
            expected_version=expected_version,
        )
        try:
            applied = self._apply_import(actor, record.payload)
        except TypeError as exc:
            raise ValueError(f"invalid staged import payload: {exc}") from exc
        self._repo.save_import(record, expected_version=expected_version)
        self.audit(
            actor,
            "lab:import_approve",
            "lab_catalogue_imports",
            record.id,
            before=before,
            after={
                "status": record.status.value,
                "approval_note": record.approval_note,
                "applied": applied,
            },
        )
        return record

    def reject_import(
        self, import_id: UUID, actor: ActingUser, *, reason: str, expected_version: int
    ) -> LabCatalogueImport:
        self.require(actor, "lab:catalogue_approve")
        record = self._must_import(actor.hospital_id, import_id)
        self._must_be_department_head(actor, record.department_id)
        before: dict[str, object] = {"status": record.status.value, "version": record.version}
        record.reject(actor_user_id=actor.user_id, reason=reason, expected_version=expected_version)
        self._repo.save_import(record, expected_version=expected_version)
        self.audit(
            actor,
            "lab:import_reject",
            "lab_catalogue_imports",
            record.id,
            before=before,
            after={"status": record.status.value, "approval_note": record.approval_note},
        )
        return record

    # --- Internal helpers -------------------------------------------------
    def _must_department(self, hospital_id: UUID, department_id: UUID) -> None:
        if not self._repo.department_exists(hospital_id, department_id):
            raise NotFoundError("Department not found")

    def _validate_refs(
        self, hospital_id: UUID, department_id: UUID | None, service_id: UUID | None
    ) -> None:
        if department_id is not None:
            self._must_department(hospital_id, department_id)
        if service_id is not None and not self._repo.service_exists(hospital_id, service_id):
            raise ValueError("service_id does not exist in this hospital")

    def _must_test(self, hospital_id: UUID, lab_test_id: UUID) -> LabTest:
        test = self._repo.get_test(lab_test_id)
        if test is None or test.hospital_id != hospital_id:
            raise NotFoundError("Lab test not found")
        return test

    def _must_profile(self, hospital_id: UUID, lab_profile_id: UUID) -> LabProfile:
        profile = self._repo.get_profile(lab_profile_id)
        if profile is None or profile.hospital_id != hospital_id:
            raise NotFoundError("Lab profile not found")
        return profile

    def _must_parameter(self, hospital_id: UUID, parameter_id: UUID) -> LabParameter:
        parameter = self._repo.get_parameter(parameter_id)
        if parameter is None:
            raise NotFoundError("Lab parameter not found")
        self._must_test(hospital_id, parameter.lab_test_id)
        return parameter

    def _must_import(self, hospital_id: UUID, import_id: UUID) -> LabCatalogueImport:
        record = self._repo.get_import(import_id, hospital_id)
        if record is None:
            raise NotFoundError("Staged import not found")
        return record

    def _must_be_department_head(self, actor: ActingUser, department_id: UUID) -> None:
        head = self._repo.department_head(actor.hospital_id, department_id)
        if head != actor.user_id:
            self.audit(
                actor,
                "access:denied",
                "departments",
                department_id,
                after={"required": "department_head", "department_id": str(department_id)},
            )
            raise AuthorizationError("Only the department head may sign off this import")

    def _resolve_test_ids(self, hospital_id: UUID, test_ids: Sequence[UUID]) -> tuple[UUID, ...]:
        resolved: list[UUID] = []
        seen: set[UUID] = set()
        for test_id in test_ids:
            self._must_test(hospital_id, test_id)
            if test_id in seen:
                raise ConflictError("Duplicate test in lab profile")
            seen.add(test_id)
            resolved.append(test_id)
        return tuple(resolved)

    def _add_test(self, hospital_id: UUID, cmd: CreateLabTest) -> LabTest:
        self._validate_refs(hospital_id, cmd.department_id, cmd.service_id)
        if self._repo.get_test_by_code(hospital_id, cmd.code.upper()):
            raise ConflictError("Lab test code already exists")
        test = LabTest.create(hospital_id=hospital_id, **asdict(cmd))
        self._repo.add_test(test)
        return test

    def _add_profile(self, hospital_id: UUID, cmd: CreateLabProfile) -> LabProfile:
        self._validate_refs(hospital_id, cmd.department_id, cmd.service_id)
        if self._repo.get_profile_by_code(hospital_id, cmd.code.upper()):
            raise ConflictError("Lab profile code already exists")
        profile = LabProfile.create(
            hospital_id=hospital_id,
            code=cmd.code,
            name=cmd.name,
            category=cmd.category,
            department_id=cmd.department_id,
            loinc_code=cmd.loinc_code,
            specimen_type=cmd.specimen_type,
            service_id=cmd.service_id,
        )
        test_ids = self._resolve_test_ids(hospital_id, cmd.test_ids)
        self._repo.add_profile(profile, list(test_ids))
        return profile

    def _add_parameter(self, hospital_id: UUID, cmd: CreateLabParameter) -> LabParameter:
        self._must_test(hospital_id, cmd.lab_test_id)
        if self._repo.get_parameter_by_code(cmd.lab_test_id, cmd.code.upper()):
            raise ConflictError("Parameter code already exists for this lab test")
        parameter = LabParameter.create(**asdict(cmd))
        self._repo.add_parameter(parameter)
        return parameter

    def _add_range(self, hospital_id: UUID, cmd: CreateReferenceRange) -> ReferenceRange:
        self._must_parameter(hospital_id, cmd.parameter_id)
        window = ReferenceRange.create(**asdict(cmd))
        if window.effective_to is None:
            prior_end = window.effective_from - timedelta(days=1)
            self._repo.close_active_range(
                window.parameter_id,
                effective_to=prior_end,
                age_min_days=window.age_min_days,
                age_max_days=window.age_max_days,
                sex=window.sex,
            )
        self._repo.add_reference_range(window)
        return window

    def _apply_import(self, actor: ActingUser, payload: list[dict[str, Any]]) -> dict[str, int]:
        test_by_code: dict[str, UUID] = {}
        parameter_by_code: dict[tuple[UUID, str], UUID] = {}
        applied = {"tests": 0, "parameters": 0, "ranges": 0, "profiles": 0}

        def resolve_test(fields: dict[str, Any]) -> UUID:
            if "lab_test_id" in fields:
                test_id = UUID(str(fields["lab_test_id"]))
                self._must_test(actor.hospital_id, test_id)
                return test_id
            code = str(fields["test_code"]).upper()
            if code in test_by_code:
                return test_by_code[code]
            existing = self._repo.get_test_by_code(actor.hospital_id, code)
            if existing is None:
                raise ValueError(f"staged reference to unknown test code: {code}")
            return existing.id

        def resolve_parameter(fields: dict[str, Any]) -> UUID:
            if "parameter_id" in fields:
                param_id = UUID(str(fields["parameter_id"]))
                self._must_parameter(actor.hospital_id, param_id)
                return param_id
            test_id = resolve_test(fields)
            code = str(fields["parameter_code"]).upper()
            key = (test_id, code)
            if key in parameter_by_code:
                return parameter_by_code[key]
            existing = self._repo.get_parameter_by_code(test_id, code)
            if existing is None:
                raise ValueError(f"staged reference to unknown parameter code: {code}")
            return existing.id

        def as_date(value: Any) -> date:
            return value if isinstance(value, date) else date.fromisoformat(str(value))

        for kind in ("test", "parameter", "range", "profile"):
            for entry in payload:
                if entry["kind"] != kind:
                    continue
                fields = entry["fields"]
                if kind == "test":
                    created = self._add_test(actor.hospital_id, CreateLabTest(**fields))
                    test_by_code[created.code] = created.id
                    applied["tests"] += 1
                elif kind == "parameter":
                    test_id = resolve_test(fields)
                    data = {
                        k: v for k, v in fields.items() if k not in {"test_code", "lab_test_id"}
                    }
                    created_param = self._add_parameter(
                        actor.hospital_id,
                        CreateLabParameter(lab_test_id=test_id, **data),
                    )
                    parameter_by_code[(test_id, created_param.code)] = created_param.id
                    applied["parameters"] += 1
                elif kind == "range":
                    parameter_id = resolve_parameter(fields)
                    data = {
                        k: v
                        for k, v in fields.items()
                        if k not in {"parameter_code", "parameter_id"}
                    }
                    data["effective_from"] = as_date(data["effective_from"])
                    if data.get("effective_to") is not None:
                        data["effective_to"] = as_date(data["effective_to"])
                    self._add_range(
                        actor.hospital_id, CreateReferenceRange(parameter_id=parameter_id, **data)
                    )
                    applied["ranges"] += 1
                else:
                    codes = fields.get("test_codes")
                    test_ids: list[UUID] = (
                        [resolve_test({"test_code": code}) for code in codes]
                        if codes is not None
                        else [UUID(str(x)) for x in fields.get("lab_test_ids", [])]
                    )
                    profile_data = {
                        k: v for k, v in fields.items() if k not in {"test_codes", "lab_test_ids"}
                    }
                    self._add_profile(
                        actor.hospital_id,
                        CreateLabProfile(**profile_data, test_ids=tuple(test_ids)),
                    )
                    applied["profiles"] += 1
        return applied

    @staticmethod
    def _test_dict(test: LabTest) -> dict[str, object]:
        return {
            "code": test.code,
            "name": test.name,
            "category": test.category.value,
            "specimen_type": test.specimen_type,
            "loinc_code": test.loinc_code,
            "expected_tat_minutes": test.expected_tat_minutes,
            "status": test.status.value,
            "version": test.version,
        }

    @staticmethod
    def _profile_dict(
        profile: LabProfile, test_ids: Sequence[UUID] | None = None
    ) -> dict[str, object]:
        return {
            "code": profile.code,
            "name": profile.name,
            "category": profile.category.value,
            "status": profile.status.value,
            "version": profile.version,
            "test_ids": [str(x) for x in (test_ids or [])],
        }

    @staticmethod
    def _parameter_dict(parameter: LabParameter) -> dict[str, object]:
        return {
            "lab_test_id": str(parameter.lab_test_id),
            "code": parameter.code,
            "name": parameter.name,
            "data_type": parameter.data_type.value,
            "unit": parameter.unit,
            "decimal_precision": parameter.decimal_precision,
            "delta_check_pct": parameter.delta_check_pct,
        }

    @staticmethod
    def _range_dict(reference_range: ReferenceRange) -> dict[str, object]:
        return {
            "parameter_id": str(reference_range.parameter_id),
            "effective_from": reference_range.effective_from.isoformat(),
            "effective_to": reference_range.effective_to.isoformat()
            if reference_range.effective_to
            else None,
            "age_min_days": reference_range.age_min_days,
            "age_max_days": reference_range.age_max_days,
            "sex": reference_range.sex,
            "low_value": reference_range.low_value,
            "high_value": reference_range.high_value,
            "critical_low": reference_range.critical_low,
            "critical_high": reference_range.critical_high,
            "version": reference_range.version,
        }
