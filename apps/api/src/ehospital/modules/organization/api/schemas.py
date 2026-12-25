"""Request and response schemas for the Organization API."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field


class HospitalProfileUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    legal_name: str | None = Field(default=None, max_length=250)
    timezone: str = Field(default="Asia/Karachi", max_length=64)
    currency_code: str = Field(default="PKR", min_length=3, max_length=3)
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    website: str | None = Field(default=None, max_length=254)
    logo_url: str | None = Field(default=None, max_length=500)
    registration_no: str | None = Field(default=None, max_length=120)
    licence_no: str | None = Field(default=None, max_length=120)


class HospitalProfileResponse(BaseModel):
    id: UUID
    code: str
    name: str
    legal_name: str | None
    timezone: str
    currency_code: str
    status: str
    address: str | None
    phone: str | None
    email: str | None
    website: str | None
    logo_url: str | None
    registration_no: str | None
    licence_no: str | None
    settings_version: int


class HospitalSettingsSchema(BaseModel):
    date_format: str = "DD-MMM-YYYY"
    invoice_format: str = "A4"
    receipt_format: str = "80mm"
    token_prefix: str = "T"
    notification_channels: list[str] = Field(default_factory=lambda: ["INAPP"])
    queue_priority_categories: list[str] = Field(default_factory=list)


class HospitalSettingsUpdateRequest(BaseModel):
    settings: HospitalSettingsSchema
    expected_version: int | None = Field(default=None, ge=1)
    reason: str | None = Field(default=None, max_length=300)


class HospitalSettingsResponse(BaseModel):
    settings: dict[str, object]
    version: int


class HospitalSettingsHistoryEntry(BaseModel):
    version: int
    settings: dict[str, object]
    changed_by: str | None
    changed_at: str | None
    reason: str | None


class BranchCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=40)


class BranchUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=40)


class BranchResponse(BaseModel):
    id: UUID
    code: str
    name: str
    address: str | None
    phone: str | None
    status: str


class DepartmentCreateRequest(BaseModel):
    branch_id: UUID
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=1, max_length=150)
    department_type: str | None = Field(default=None, max_length=40)
    head_user_id: UUID | None = None
    opd_days: list[str] = Field(default_factory=list)
    operating_hours: dict[str, str] = Field(default_factory=dict)


class DepartmentUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    department_type: str | None = Field(default=None, max_length=40)
    head_user_id: UUID | None = None
    opd_days: list[str] = Field(default_factory=list)
    operating_hours: dict[str, str] = Field(default_factory=dict)


class DepartmentResponse(BaseModel):
    id: UUID
    branch_id: UUID
    code: str
    name: str
    department_type: str | None
    head_user_id: UUID | None
    opd_days: list[str]
    operating_hours: dict[str, str]
    status: str


class StaffCreateRequest(BaseModel):
    branch_id: UUID
    employee_no: str = Field(min_length=1, max_length=50)
    full_name: str = Field(min_length=1, max_length=180)
    department_id: UUID | None = None
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    designation: str | None = Field(default=None, max_length=120)
    joining_date: date | None = None
    cnic: str | None = Field(default=None, max_length=20)


class StaffUpdateRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=180)
    department_id: UUID | None = None
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    designation: str | None = Field(default=None, max_length=120)


class StaffResponse(BaseModel):
    id: UUID
    branch_id: UUID
    employee_no: str
    full_name: str
    department_id: UUID | None
    phone: str | None
    email: str | None
    designation: str | None
    joining_date: date | None
    cnic_last4: str | None
    status: str


Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)]


class DoctorCreateRequest(BaseModel):
    staff_id: UUID
    registration_no: str = Field(min_length=1, max_length=100)
    credential_expiry: date
    specialty: str | None = Field(default=None, max_length=120)
    qualification: str | None = None
    consultation_fee: Money = Decimal("0.00")
    credential_alert_days: int = Field(default=30, ge=1, le=365)


class DoctorUpdateRequest(BaseModel):
    registration_no: str = Field(min_length=1, max_length=100)
    credential_expiry: date
    specialty: str | None = Field(default=None, max_length=120)
    qualification: str | None = None
    consultation_fee: Money = Decimal("0.00")
    credential_alert_days: int | None = Field(default=None, ge=1, le=365)


class DoctorResponse(BaseModel):
    id: UUID
    staff_id: UUID
    registration_no: str
    specialty: str | None
    qualification: str | None
    consultation_fee: Decimal
    credential_expiry: date | None
    credential_alert_days: int
    status: str


class CredentialAlertResponse(BaseModel):
    doctor_id: str
    staff_id: str
    registration_no: str
    credential_expiry: str
    days_remaining: int
    status: str
    alert_days: int


class ServiceCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=1, max_length=180)
    category: str = Field(min_length=1, max_length=50)
    department_id: UUID | None = None
    description: str | None = None
    tax_applicable: bool = False


class ServiceUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    category: str = Field(min_length=1, max_length=50)
    department_id: UUID | None = None
    description: str | None = None
    tax_applicable: bool = False


class ServiceResponse(BaseModel):
    id: UUID
    code: str
    name: str
    category: str
    department_id: UUID | None
    description: str | None
    tax_applicable: bool
    status: str


class ServicePriceCreateRequest(BaseModel):
    branch_id: UUID
    payer_code: str = Field(min_length=1, max_length=60)
    amount: Money
    effective_from: date
    reason: str = Field(min_length=1, max_length=300)


class ServicePriceResponse(BaseModel):
    id: UUID
    service_id: UUID
    branch_id: UUID
    payer_code: str
    amount: Decimal
    effective_from: date
    effective_to: date | None
    change_reason: str | None
    created_by: UUID | None
    created_at: datetime
