"""Department master data (ADM-001, ADM-004)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.modules.organization.domain.branch import normalize_code

_DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
_HOURS = re.compile(r"^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$")


class DepartmentStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


def validate_opd_days(days: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    cleaned = tuple(dict.fromkeys(day.strip().upper() for day in days))
    invalid = [day for day in cleaned if day not in _DAYS]
    if invalid:
        raise ValueError(f"Invalid OPD day(s): {', '.join(invalid)}")
    return cleaned


def validate_operating_hours(hours: dict[str, str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for day, window in hours.items():
        key = day.strip().upper()
        if key not in _DAYS:
            raise ValueError(f"Invalid operating-hours day: {day}")
        if not isinstance(window, str) or not _HOURS.fullmatch(window.strip()):
            raise ValueError("operating_hours values must look like HH:MM-HH:MM")
        start, end = window.strip().split("-")
        if end <= start:
            raise ValueError("operating_hours end must be after start")
        result[key] = window.strip()
    return result


@dataclass(slots=True)
class Department:
    id: UUID
    hospital_id: UUID
    branch_id: UUID
    code: str
    name: str
    department_type: str | None = None
    head_user_id: UUID | None = None
    opd_days: tuple[str, ...] = ()
    operating_hours: dict[str, str] = field(default_factory=dict)
    status: DepartmentStatus = DepartmentStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        code: str,
        name: str,
        department_type: str | None = None,
        head_user_id: UUID | None = None,
        opd_days: list[str] | tuple[str, ...] = (),
        operating_hours: dict[str, str] | None = None,
    ) -> Department:
        clean_name = name.strip()
        if not clean_name or len(clean_name) > 150:
            raise ValueError("Department name is required and at most 150 characters")
        dtype = (
            department_type.strip().upper() if department_type and department_type.strip() else None
        )
        if dtype is not None and len(dtype) > 40:
            raise ValueError("department_type must be at most 40 characters")
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            branch_id=branch_id,
            code=normalize_code(code),
            name=clean_name,
            department_type=dtype,
            head_user_id=head_user_id,
            opd_days=validate_opd_days(opd_days),
            operating_hours=validate_operating_hours(operating_hours or {}),
        )

    @property
    def is_active(self) -> bool:
        return self.status == DepartmentStatus.ACTIVE

    def update(
        self,
        *,
        name: str,
        department_type: str | None,
        head_user_id: UUID | None,
        opd_days: list[str] | tuple[str, ...],
        operating_hours: dict[str, str],
    ) -> None:
        clean_name = name.strip()
        if not clean_name or len(clean_name) > 150:
            raise ValueError("Department name is required and at most 150 characters")
        self.name = clean_name
        dtype = (
            department_type.strip().upper() if department_type and department_type.strip() else None
        )
        if dtype is not None and len(dtype) > 40:
            raise ValueError("department_type must be at most 40 characters")
        self.department_type = dtype
        self.head_user_id = head_user_id
        self.opd_days = validate_opd_days(opd_days)
        self.operating_hours = validate_operating_hours(operating_hours)
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        self.status = DepartmentStatus.INACTIVE
        self.updated_at = datetime.now(UTC)

    def reactivate(self) -> None:
        self.status = DepartmentStatus.ACTIVE
        self.updated_at = datetime.now(UTC)
