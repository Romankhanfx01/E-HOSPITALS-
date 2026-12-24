"""Laboratory catalogue domain (Phase 3.1, LAB-001).

Owns tests, panels/profiles, parameters, versioned age/sex reference ranges and
department-head signed staged imports. Orders, samples and results belong to
later sub-phases and are intentionally absent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from ehospital.shared.errors import AuthorizationError, ConflictError

_CODE = re.compile(r"^[A-Z0-9][A-Z0-9._-]{0,59}$")


def _validate_delta_check_pct(value: float | None) -> None:
    if value is not None and not 0 <= value <= 100:
        raise ValueError("delta_check_pct must be between 0 and 100")


_LOINC = re.compile(r"^[0-9]{5}-[0-9]$")
_STAGED_KINDS = frozenset({"test", "parameter", "range", "profile"})


class CatalogueStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class LabCategory(StrEnum):
    HEMATOLOGY = "HEMATOLOGY"
    BIOCHEMISTRY = "BIOCHEMISTRY"
    MICROBIOLOGY = "MICROBIOLOGY"
    SEROLOGY = "SEROLOGY"
    IMMUNOLOGY = "IMMUNOLOGY"
    CLINICAL_PATHOLOGY = "CLINICAL_PATHOLOGY"
    OTHER = "OTHER"


class ProfileCategory(StrEnum):
    HEMATOLOGY = "HEMATOLOGY"
    BIOCHEMISTRY = "BIOCHEMISTRY"
    MICROBIOLOGY = "MICROBIOLOGY"
    SEROLOGY = "SEROLOGY"
    IMMUNOLOGY = "IMMUNOLOGY"
    CLINICAL_PATHOLOGY = "CLINICAL_PATHOLOGY"
    PANEL = "PANEL"
    OTHER = "OTHER"


class ParameterDataType(StrEnum):
    NUMERIC = "NUMERIC"
    QUALITATIVE = "QUALITATIVE"
    TEXT = "TEXT"


class RangeSex(StrEnum):
    M = "M"
    F = "F"
    ANY = "ANY"


class ImportStatus(StrEnum):
    STAGED = "STAGED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


def normalize_code(value: str, field_name: str = "code") -> str:
    code = value.strip().upper()
    if not _CODE.fullmatch(code):
        raise ValueError(f"{field_name} must be 1-60 uppercase letters, digits, '.', '_' or '-'")
    return code


def _text(value: str, field_name: str, max_length: int, *, required: bool = True) -> str:
    cleaned = value.strip()
    if not cleaned and required:
        raise ValueError(f"{field_name} is required")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must be at most {max_length} characters")
    return cleaned


def _optional_text(value: str | None, field_name: str, max_length: int) -> str | None:
    return None if value is None else _text(value, field_name, max_length)


def _loinc(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    code = value.strip()
    if not _LOINC.fullmatch(code):
        raise ValueError("loinc_code must match NNNNN-N")
    return code


def _enum[T: StrEnum](enum_cls: type[T], value: str, field_name: str) -> T:
    try:
        return enum_cls(value.strip().upper())
    except ValueError as exc:
        raise ValueError(f"invalid {field_name}") from exc


def _age_band(age_min_days: int | None, age_max_days: int | None) -> tuple[int | None, int | None]:
    if age_min_days is not None and age_min_days < 0:
        raise ValueError("age_min_days must be non-negative")
    if age_max_days is not None and age_max_days < 0:
        raise ValueError("age_max_days must be non-negative")
    if age_min_days is not None and age_max_days is not None and age_max_days < age_min_days:
        raise ValueError("age_max_days must be >= age_min_days")
    return age_min_days, age_max_days


def _check_bounds(low: float | None, high: float | None, label: str) -> None:
    if low is not None and high is not None and high < low:
        raise ValueError(f"{label} high must be >= low")


def _effective_window(effective_from: date, effective_to: date | None) -> tuple[date, date | None]:
    if effective_to is not None and effective_to < effective_from:
        raise ValueError("effective_to must be >= effective_from")
    return effective_from, effective_to


@dataclass(slots=True)
class LabTest:
    id: UUID
    hospital_id: UUID
    code: str
    name: str
    category: LabCategory
    specimen_type: str | None = None
    department_id: UUID | None = None
    loinc_code: str | None = None
    specimen_quantity: str | None = None
    container: str | None = None
    preparation_instructions: str | None = None
    expected_tat_minutes: int | None = None
    service_id: UUID | None = None
    status: CatalogueStatus = CatalogueStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    version: int = 1

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        code: str,
        name: str,
        category: str = "BIOCHEMISTRY",
        specimen_type: str | None = None,
        department_id: UUID | None = None,
        loinc_code: str | None = None,
        specimen_quantity: str | None = None,
        container: str | None = None,
        preparation_instructions: str | None = None,
        expected_tat_minutes: int | None = None,
        service_id: UUID | None = None,
    ) -> LabTest:
        if expected_tat_minutes is not None and expected_tat_minutes <= 0:
            raise ValueError("expected_tat_minutes must be positive")
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            code=normalize_code(code),
            name=_text(name, "name", 180),
            category=_enum(LabCategory, category, "category"),
            specimen_type=_optional_text(specimen_type, "specimen_type", 80),
            department_id=department_id,
            loinc_code=_loinc(loinc_code),
            specimen_quantity=_optional_text(specimen_quantity, "specimen_quantity", 80),
            container=_optional_text(container, "container", 80),
            preparation_instructions=_optional_text(
                preparation_instructions, "preparation_instructions", 2000
            ),
            expected_tat_minutes=expected_tat_minutes,
            service_id=service_id,
        )

    def update(self, **changes: Any) -> None:
        allowed = {
            "name",
            "category",
            "specimen_type",
            "loinc_code",
            "specimen_quantity",
            "container",
            "preparation_instructions",
            "expected_tat_minutes",
            "service_id",
        }
        unexpected = set(changes) - allowed
        if unexpected:
            raise ValueError(f"immutable or unknown fields: {', '.join(sorted(unexpected))}")
        if "name" in changes:
            changes["name"] = _text(changes["name"], "name", 180)
        if "category" in changes:
            changes["category"] = _enum(LabCategory, changes["category"], "category")
        for key in ("specimen_type", "specimen_quantity", "container", "preparation_instructions"):
            if key in changes:
                changes[key] = _optional_text(
                    changes[key], key, 2000 if key == "preparation_instructions" else 80
                )  # noqa: E501
        if "loinc_code" in changes:
            changes["loinc_code"] = _loinc(changes["loinc_code"])
        if "expected_tat_minutes" in changes:
            tat = changes["expected_tat_minutes"]
            if tat is not None and tat <= 0:
                raise ValueError("expected_tat_minutes must be positive")
        for key, value in changes.items():
            setattr(self, key, value)
        self.version += 1
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        if self.status is CatalogueStatus.INACTIVE:
            raise ValueError("lab test is already inactive")
        self.status = CatalogueStatus.INACTIVE
        self.version += 1
        self.updated_at = datetime.now(UTC)


@dataclass(slots=True)
class LabProfile:
    id: UUID
    hospital_id: UUID
    code: str
    name: str
    category: ProfileCategory = ProfileCategory.PANEL
    department_id: UUID | None = None
    loinc_code: str | None = None
    specimen_type: str | None = None
    service_id: UUID | None = None
    status: CatalogueStatus = CatalogueStatus.ACTIVE
    version: int = 1
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        code: str,
        name: str,
        category: str = "PANEL",
        department_id: UUID | None = None,
        loinc_code: str | None = None,
        specimen_type: str | None = None,
        service_id: UUID | None = None,
    ) -> LabProfile:
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            code=normalize_code(code),
            name=_text(name, "name", 180),
            category=_enum(ProfileCategory, category, "category"),
            department_id=department_id,
            loinc_code=_loinc(loinc_code),
            specimen_type=_optional_text(specimen_type, "specimen_type", 80),
            service_id=service_id,
        )

    def update(self, **changes: Any) -> None:
        allowed = {"name", "category", "loinc_code", "specimen_type", "service_id"}
        unexpected = set(changes) - allowed
        if unexpected:
            raise ValueError(f"immutable or unknown fields: {', '.join(sorted(unexpected))}")
        if "name" in changes:
            changes["name"] = _text(changes["name"], "name", 180)
        if "category" in changes:
            changes["category"] = _enum(ProfileCategory, changes["category"], "category")
        if "loinc_code" in changes:
            changes["loinc_code"] = _loinc(changes["loinc_code"])
        if "specimen_type" in changes:
            changes["specimen_type"] = _optional_text(changes["specimen_type"], "specimen_type", 80)
        for key, value in changes.items():
            setattr(self, key, value)
        self.version += 1
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        if self.status is CatalogueStatus.INACTIVE:
            raise ValueError("lab profile is already inactive")
        self.status = CatalogueStatus.INACTIVE
        self.version += 1
        self.updated_at = datetime.now(UTC)


@dataclass(slots=True)
class LabParameter:
    id: UUID
    lab_test_id: UUID
    code: str
    name: str
    data_type: ParameterDataType = ParameterDataType.NUMERIC
    unit: str | None = None
    decimal_precision: int | None = None
    delta_check_pct: float | None = None
    status: CatalogueStatus = CatalogueStatus.ACTIVE
    version: int = 1
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        lab_test_id: UUID,
        code: str,
        name: str,
        data_type: str = "NUMERIC",
        unit: str | None = None,
        decimal_precision: int | None = None,
        delta_check_pct: float | None = None,
    ) -> LabParameter:
        dtype = _enum(ParameterDataType, data_type, "data_type")
        if decimal_precision is None and dtype is ParameterDataType.NUMERIC:
            decimal_precision = 2
        if decimal_precision is not None and not 0 <= decimal_precision <= 10:
            raise ValueError("decimal_precision must be between 0 and 10")
        if dtype is not ParameterDataType.NUMERIC and decimal_precision is not None:
            raise ValueError("decimal_precision applies only to NUMERIC parameters")
        _validate_delta_check_pct(delta_check_pct)
        return cls(
            id=uuid4(),
            lab_test_id=lab_test_id,
            code=normalize_code(code),
            name=_text(name, "name", 160),
            data_type=dtype,
            unit=_optional_text(unit, "unit", 40),
            decimal_precision=decimal_precision,
            delta_check_pct=delta_check_pct,
        )

    @classmethod
    def with_delta_check(
        cls, parameter: LabParameter, delta_check_pct: float | None
    ) -> LabParameter:
        """Return a new version with a changed delta-check threshold (LAB-004)."""
        _validate_delta_check_pct(delta_check_pct)
        return replace(
            parameter,
            delta_check_pct=delta_check_pct,
            version=parameter.version + 1,
            updated_at=datetime.now(UTC),
        )


@dataclass(slots=True)
class ReferenceRange:
    id: UUID
    parameter_id: UUID
    effective_from: date
    age_min_days: int | None = None
    age_max_days: int | None = None
    sex: str | None = None
    low_value: float | None = None
    high_value: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None
    effective_to: date | None = None
    version: int = 1
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        parameter_id: UUID,
        effective_from: date,
        effective_to: date | None = None,
        age_min_days: int | None = None,
        age_max_days: int | None = None,
        sex: str | None = None,
        low_value: float | None = None,
        high_value: float | None = None,
        critical_low: float | None = None,
        critical_high: float | None = None,
    ) -> ReferenceRange:
        _effective_window(effective_from, effective_to)
        _age_band(age_min_days, age_max_days)
        _check_bounds(low_value, high_value, "reference")
        _check_bounds(critical_low, critical_high, "critical")
        normalized_sex = (
            None
            if sex is None or sex.strip().upper() == "ANY"
            else _enum(RangeSex, sex, "sex").value
        )  # noqa: E501
        return cls(
            id=uuid4(),
            parameter_id=parameter_id,
            effective_from=effective_from,
            effective_to=effective_to,
            age_min_days=age_min_days,
            age_max_days=age_max_days,
            sex=normalized_sex,
            low_value=low_value,
            high_value=high_value,
            critical_low=critical_low,
            critical_high=critical_high,
        )

    def matches(self, *, on_date: date, age_days: int | None, sex: str | None) -> bool:
        if not self.effective_from <= on_date:
            return False
        if self.effective_to is not None and on_date > self.effective_to:
            return False
        if age_days is not None:
            if self.age_min_days is not None and age_days < self.age_min_days:
                return False
            if self.age_max_days is not None and age_days > self.age_max_days:
                return False
        if sex is not None and self.sex not in (None, "ANY", sex):
            return False
        return True


@dataclass(slots=True)
class LabCatalogueImport:
    id: UUID
    hospital_id: UUID
    department_id: UUID
    source_label: str
    payload: list[dict[str, Any]]
    status: ImportStatus
    staged_by: UUID
    staged_at: datetime
    approved_by: UUID | None = None
    approved_at: datetime | None = None
    approval_note: str | None = None
    version: int = 1
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def stage(
        cls,
        *,
        hospital_id: UUID,
        department_id: UUID,
        source_label: str,
        payload: Any,
        staged_by: UUID,
    ) -> LabCatalogueImport:
        if not isinstance(payload, list) or not payload:
            raise ValueError("staged payload must be a non-empty array")
        if len(payload) > 200:
            raise ValueError("staged payload must contain at most 200 entries")
        normalized = [validate_staged_entry(item) for item in payload]
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            department_id=department_id,
            source_label=_text(source_label, "source_label", 160),
            payload=normalized,
            status=ImportStatus.STAGED,
            staged_by=staged_by,
            staged_at=datetime.now(UTC),
        )

    def approve(self, *, actor_user_id: UUID, approval_note: str, expected_version: int) -> None:
        if self.status is not ImportStatus.STAGED:
            raise ValueError("only a STAGED import can be approved")
        if expected_version != self.version:
            raise ConflictError("import was modified concurrently; retry")
        if self.staged_by == actor_user_id:
            raise AuthorizationError("department head cannot approve their own staged import")
        self.approval_note = _text(approval_note, "approval_note", 1000)
        self.status = ImportStatus.APPROVED
        self.approved_by = actor_user_id
        self.approved_at = datetime.now(UTC)
        self.version += 1
        self.updated_at = self.approved_at

    def reject(self, *, actor_user_id: UUID, reason: str, expected_version: int) -> None:
        if self.status is not ImportStatus.STAGED:
            raise ValueError("only a STAGED import can be rejected")
        if expected_version != self.version:
            raise ConflictError("import was modified concurrently; retry")
        self.approval_note = _text(reason, "reason", 1000)
        self.status = ImportStatus.REJECTED
        self.approved_by = actor_user_id
        self.approved_at = datetime.now(UTC)
        self.version += 1
        self.updated_at = self.approved_at


def validate_staged_entry(item: Any) -> dict[str, Any]:
    """Validate one staged catalogue row without permitting catalogue mutation."""
    if not isinstance(item, dict):
        raise ValueError("each staged entry must be an object")
    kind = item.get("kind")
    if kind not in _STAGED_KINDS:
        raise ValueError("staged entry kind must be test, parameter, range or profile")
    fields = item.get("fields")
    if not isinstance(fields, dict) or not fields:
        raise ValueError("staged entry fields must be a non-empty object")
    forbidden = {"hospital_id", "status", "version", "created_at", "updated_at", "approved_by"}
    if forbidden & set(fields):
        raise ValueError("staged entry contains restricted fields")
    normalized: dict[str, Any] = {"kind": kind, "fields": dict(fields)}
    if "code" in normalized["fields"]:
        normalized["fields"]["code"] = normalize_code(str(normalized["fields"]["code"]))
    if "loinc_code" in normalized["fields"]:
        normalized["fields"]["loinc_code"] = _loinc(str(normalized["fields"]["loinc_code"]))
    if kind == "test":
        try:
            LabTest.create(hospital_id=uuid4(), **normalized["fields"])
        except TypeError as exc:
            raise ValueError(f"invalid staged test fields: {exc}") from exc
    elif kind == "parameter":
        fields_ = normalized["fields"]
        if not ("lab_test_id" in fields_ or "test_code" in fields_):
            raise ValueError("staged parameter requires lab_test_id or test_code")
        _enum(ParameterDataType, str(fields_.get("data_type", "NUMERIC")), "data_type")
    elif kind == "range":
        fields_ = normalized["fields"]
        if not ("parameter_id" in fields_ or "parameter_code" in fields_):
            raise ValueError("staged range requires parameter_id or parameter_code")
        ref = dict(fields_)
        ref.pop("parameter_id", None)
        ref.pop("parameter_code", None)
        if "effective_from" in ref and isinstance(ref["effective_from"], str):
            ref["effective_from"] = date.fromisoformat(ref["effective_from"])
        if "effective_to" in ref and isinstance(ref["effective_to"], str):
            ref["effective_to"] = date.fromisoformat(ref["effective_to"])
        try:
            ReferenceRange.create(parameter_id=uuid4(), **ref)
        except TypeError as exc:
            raise ValueError(f"invalid staged range fields: {exc}") from exc
    elif kind == "profile":
        fields_ = normalized["fields"]
        if "test_codes" not in fields_ and "lab_test_ids" not in fields_:
            raise ValueError("staged profile requires test_codes or lab_test_ids")
        _enum(ProfileCategory, str(fields_.get("category", "PANEL")), "category")
    return normalized
