"""Staff and doctor records with credential expiry tracking (ADM-003)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from ehospital.shared.money import CENT


class StaffStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class CredentialStatus(StrEnum):
    VALID = "VALID"
    EXPIRING = "EXPIRING"
    EXPIRED = "EXPIRED"


def normalize_cnic(value: str) -> str:
    digits = "".join(ch for ch in value if ch not in " -")
    if len(digits) != 13 or not digits.isdigit():
        raise ValueError("CNIC must be exactly 13 digits")
    return digits


def validate_fee(amount: Decimal) -> Decimal:
    if not isinstance(amount, Decimal):
        raise TypeError("Consultation fee must be a Decimal")
    if not amount.is_finite() or amount < 0:
        raise ValueError("Consultation fee must be zero or positive")
    exponent = amount.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -2:
        raise ValueError("Consultation fee supports at most two decimal places")
    return amount.quantize(CENT)


@dataclass(slots=True)
class Staff:
    id: UUID
    hospital_id: UUID
    branch_id: UUID
    employee_no: str
    full_name: str
    department_id: UUID | None = None
    phone: str | None = None
    email: str | None = None
    designation: str | None = None
    joining_date: date | None = None
    user_id: UUID | None = None
    cnic_last4: str | None = None
    status: StaffStatus = StaffStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        employee_no: str,
        full_name: str,
        department_id: UUID | None = None,
        phone: str | None = None,
        email: str | None = None,
        designation: str | None = None,
        joining_date: date | None = None,
        cnic: str | None = None,
    ) -> Staff:
        emp = employee_no.strip().upper()
        if not emp or len(emp) > 50:
            raise ValueError("employee_no is required and at most 50 characters")
        name = full_name.strip()
        if not name or len(name) > 180:
            raise ValueError("Staff full_name is required and at most 180 characters")
        if joining_date is not None and joining_date > datetime.now(UTC).date():
            raise ValueError("joining_date cannot be in the future")
        cnic_last4 = None
        if cnic is not None and cnic.strip():
            cnic_last4 = normalize_cnic(cnic)[-4:]
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            branch_id=branch_id,
            employee_no=emp,
            full_name=name,
            department_id=department_id,
            phone=phone.strip() if phone and phone.strip() else None,
            email=email.strip() if email and email.strip() else None,
            designation=designation.strip() if designation and designation.strip() else None,
            joining_date=joining_date,
            cnic_last4=cnic_last4,
        )

    def update(
        self,
        *,
        full_name: str,
        department_id: UUID | None,
        phone: str | None,
        email: str | None,
        designation: str | None,
    ) -> None:
        name = full_name.strip()
        if not name or len(name) > 180:
            raise ValueError("Staff full_name is required and at most 180 characters")
        self.full_name = name
        self.department_id = department_id
        self.phone = phone.strip() if phone and phone.strip() else None
        self.email = email.strip() if email and email.strip() else None
        self.designation = designation.strip() if designation and designation.strip() else None
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        self.status = StaffStatus.INACTIVE
        self.updated_at = datetime.now(UTC)


@dataclass(slots=True)
class Doctor:
    id: UUID
    staff_id: UUID
    hospital_id: UUID
    branch_id: UUID
    registration_no: str
    credential_expiry: date
    specialty: str | None = None
    qualification: str | None = None
    consultation_fee: Decimal = Decimal("0.00")
    credential_alert_days: int = 30
    status: StaffStatus = StaffStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not self.registration_no.strip() or len(self.registration_no.strip()) > 100:
            raise ValueError("Doctor registration_no is required and at most 100 characters")
        if not 1 <= self.credential_alert_days <= 365:
            raise ValueError("credential_alert_days must be between 1 and 365")
        self.registration_no = self.registration_no.strip().upper()
        self.consultation_fee = validate_fee(self.consultation_fee)

    @classmethod
    def create(
        cls,
        *,
        staff_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        registration_no: str,
        credential_expiry: date,
        specialty: str | None = None,
        qualification: str | None = None,
        consultation_fee: Decimal = Decimal("0.00"),
        credential_alert_days: int = 30,
    ) -> Doctor:
        return cls(
            id=uuid4(),
            staff_id=staff_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            registration_no=registration_no,
            credential_expiry=credential_expiry,
            specialty=specialty.strip() if specialty and specialty.strip() else None,
            qualification=qualification.strip()
            if qualification and qualification.strip()
            else None,
            consultation_fee=consultation_fee,
            credential_alert_days=credential_alert_days,
        )

    def credential_status(self, on_date: date) -> CredentialStatus:
        """Registration valid through the expiry date itself."""
        if self.credential_expiry < on_date:
            return CredentialStatus.EXPIRED
        if (self.credential_expiry - on_date).days <= self.credential_alert_days:
            return CredentialStatus.EXPIRING
        return CredentialStatus.VALID

    def raise_credential_alert(self, on_date: date) -> bool:
        status = self.credential_status(on_date)
        return status in (CredentialStatus.EXPIRING, CredentialStatus.EXPIRED)

    def update_credentials(
        self,
        *,
        registration_no: str,
        credential_expiry: date,
        specialty: str | None,
        qualification: str | None,
        consultation_fee: Decimal,
        credential_alert_days: int | None = None,
    ) -> None:
        reg = registration_no.strip().upper()
        if not reg or len(reg) > 100:
            raise ValueError("Doctor registration_no is required and at most 100 characters")
        if credential_alert_days is not None:
            if not 1 <= credential_alert_days <= 365:
                raise ValueError("credential_alert_days must be between 1 and 365")
            self.credential_alert_days = credential_alert_days
        self.registration_no = reg
        self.credential_expiry = credential_expiry
        self.specialty = specialty.strip() if specialty and specialty.strip() else None
        self.qualification = (
            qualification.strip() if qualification and qualification.strip() else None
        )
        self.consultation_fee = validate_fee(consultation_fee)
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        self.status = StaffStatus.INACTIVE
        self.updated_at = datetime.now(UTC)
