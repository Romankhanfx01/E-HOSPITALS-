"""Command DTOs for the Organization application layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from uuid import UUID

from ehospital.modules.organization.domain.hospital import HospitalSettings


@dataclass(frozen=True, slots=True)
class UpdateHospitalProfileCommand:
    name: str
    legal_name: str | None = None
    timezone: str = "Asia/Karachi"
    currency_code: str = "PKR"
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    logo_url: str | None = None
    registration_no: str | None = None
    licence_no: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateHospitalSettingsCommand:
    settings: HospitalSettings
    expected_version: int | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class CreateBranchCommand:
    code: str
    name: str
    address: str | None = None
    phone: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateBranchCommand:
    branch_id: UUID
    name: str
    address: str | None = None
    phone: str | None = None


@dataclass(frozen=True, slots=True)
class CreateDepartmentCommand:
    branch_id: UUID
    code: str
    name: str
    department_type: str | None = None
    head_user_id: UUID | None = None
    opd_days: tuple[str, ...] = ()
    operating_hours: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class UpdateDepartmentCommand:
    department_id: UUID
    name: str
    department_type: str | None = None
    head_user_id: UUID | None = None
    opd_days: tuple[str, ...] = ()
    operating_hours: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CreateStaffCommand:
    branch_id: UUID
    employee_no: str
    full_name: str
    department_id: UUID | None = None
    phone: str | None = None
    email: str | None = None
    designation: str | None = None
    joining_date: date | None = None
    cnic: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateStaffCommand:
    staff_id: UUID
    full_name: str
    department_id: UUID | None = None
    phone: str | None = None
    email: str | None = None
    designation: str | None = None


@dataclass(frozen=True, slots=True)
class CreateDoctorCommand:
    staff_id: UUID
    registration_no: str
    credential_expiry: date
    specialty: str | None = None
    qualification: str | None = None
    consultation_fee: Decimal = Decimal("0.00")
    credential_alert_days: int = 30


@dataclass(frozen=True, slots=True)
class UpdateDoctorCommand:
    doctor_id: UUID
    registration_no: str
    credential_expiry: date
    specialty: str | None = None
    qualification: str | None = None
    consultation_fee: Decimal = Decimal("0.00")
    credential_alert_days: int | None = None


@dataclass(frozen=True, slots=True)
class CreateServiceCommand:
    code: str
    name: str
    category: str
    department_id: UUID | None = None
    description: str | None = None
    tax_applicable: bool = False


@dataclass(frozen=True, slots=True)
class UpdateServiceCommand:
    service_id: UUID
    name: str
    category: str
    department_id: UUID | None = None
    description: str | None = None
    tax_applicable: bool = False


@dataclass(frozen=True, slots=True)
class AddServicePriceCommand:
    service_id: UUID
    branch_id: UUID
    payer_code: str
    amount: Decimal
    effective_from: date
    reason: str
