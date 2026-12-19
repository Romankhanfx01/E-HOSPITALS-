"""Unit tests for Organization domain rules (ADM-001..ADM-004)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from ehospital.modules.organization.domain.branch import Branch, BranchStatus, normalize_code
from ehospital.modules.organization.domain.department import (
    Department,
    DepartmentStatus,
    validate_opd_days,
    validate_operating_hours,
)
from ehospital.modules.organization.domain.hospital import Hospital, HospitalSettings
from ehospital.modules.organization.domain.service import (
    Service,
    ServicePrice,
    ServiceStatus,
    validate_price,
)
from ehospital.modules.organization.domain.staff import (
    CredentialStatus,
    Doctor,
    Staff,
    StaffStatus,
    normalize_cnic,
    validate_fee,
)

TODAY = date(2026, 3, 15)


# ------------------------------------------------------------------ hospital settings


def test_settings_defaults_and_dict_roundtrip() -> None:
    settings = HospitalSettings()
    data = settings.to_dict()
    assert data["date_format"] == "DD-MMM-YYYY"
    assert data["receipt_format"] == "80mm"
    assert HospitalSettings.from_dict(data) == settings


def test_settings_dedupe_channels_and_categories() -> None:
    settings = HospitalSettings(
        notification_channels=("INAPP", "SMS", "INAPP"),
        queue_priority_categories=("EMERGENCY", "EMERGENCY", "ANTENATAL"),
    )
    assert settings.notification_channels == ("INAPP", "SMS")
    assert settings.queue_priority_categories == ("EMERGENCY", "ANTENATAL")


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"date_format": "MM/DD/YYYY"}, "date_format"),
        ({"invoice_format": "80mm"}, "invoice_format"),
        ({"receipt_format": "thermally"}, "receipt_format"),
        ({"token_prefix": "toolong"}, "token_prefix"),
        ({"token_prefix": "a1"}, "token_prefix"),
        ({"notification_channels": ("WHATSAPP2",)}, "notification_channels"),
        ({"queue_priority_categories": ("lower",)}, "queue_priority_categories"),
        ({"queue_priority_categories": ("A",)}, "queue_priority_categories"),
    ],
)
def test_settings_reject_invalid_values(kwargs: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        HospitalSettings(**kwargs)  # type: ignore[arg-type]


def test_settings_from_dict_rejects_unknown_key_and_wrong_types() -> None:
    with pytest.raises(ValueError, match="Unknown settings keys: surprise"):
        HospitalSettings.from_dict({"surprise": True})
    with pytest.raises(ValueError, match="notification_channels"):
        HospitalSettings.from_dict({"notification_channels": "SMS"})
    with pytest.raises(ValueError, match="queue_priority_categories"):
        HospitalSettings.from_dict({"queue_priority_categories": "EMERGENCY"})


# ------------------------------------------------------------------ hospital


def _hospital() -> Hospital:
    return Hospital(id=uuid4(), code="HOSP", name="Synthetic Hospital")


def test_hospital_apply_profile_trims_and_normalizes() -> None:
    hospital = _hospital()
    hospital.apply_profile(
        name="  City Hospital  ",
        legal_name="   ",
        timezone="Asia/Karachi",
        currency_code="pkr",
        address="  12 Mall Road ",
        phone="",
        email=" info@example.pk ",
        website="https://example.pk",
        logo_url=None,
        registration_no="REG-1",
        licence_no=None,
    )
    assert hospital.name == "City Hospital"
    assert hospital.legal_name is None
    assert hospital.currency_code == "PKR"
    assert hospital.address == "12 Mall Road"
    assert hospital.phone is None
    assert hospital.email == "info@example.pk"
    assert hospital.registration_no == "REG-1"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "  ", "name is required"),
        ("email", "not-an-email", "email"),
        ("website", "example.pk", "website"),
        ("timezone", "Mars/Olympus", "timezone"),
        ("currency_code", "RUPEE", "currency_code"),
    ],
)
def test_hospital_profile_rejects_invalid(field: str, value: str, message: str) -> None:
    hospital = _hospital()
    kwargs: dict[str, object] = {
        "name": "City Hospital",
        "legal_name": None,
        "timezone": "Asia/Karachi",
        "currency_code": "PKR",
        "address": None,
        "phone": None,
        "email": None,
        "website": None,
        "logo_url": None,
        "registration_no": None,
        "licence_no": None,
    }
    kwargs[field] = value
    with pytest.raises(ValueError, match=message):
        hospital.apply_profile(**kwargs)  # type: ignore[arg-type]


def test_hospital_settings_are_versioned_with_snapshot() -> None:
    hospital = _hospital()
    snapshot = hospital.settings_snapshot()
    assert hospital.settings_version == 1
    hospital.apply_settings(replace(snapshot, token_prefix="K"))
    assert hospital.settings_version == 2
    assert hospital.settings.token_prefix == "K"
    assert snapshot.token_prefix == "T"


# ------------------------------------------------------------------ branches & departments


def test_branch_create_normalizes_and_updates() -> None:
    branch = Branch.create(
        hospital_id=uuid4(), code=" main-1 ", name=" Main Campus ", address="  ", phone="  "
    )
    assert branch.code == "MAIN-1"
    assert branch.name == "Main Campus"
    assert branch.address is None
    assert branch.phone is None
    assert branch.status == BranchStatus.ACTIVE
    branch.update(name=" Main Campus II ", address="Road 1", phone="123")
    assert branch.name == "Main Campus II"
    assert branch.address == "Road 1"
    branch.deactivate()
    assert branch.status == BranchStatus.INACTIVE


@pytest.mark.parametrize("code", ["A", "has space", "lower!", "x" * 21])
def test_branch_code_validation(code: str) -> None:
    with pytest.raises(ValueError, match="code"):
        normalize_code(code)


def test_branch_rejects_blank_name() -> None:
    with pytest.raises(ValueError, match="name"):
        Branch.create(hospital_id=uuid4(), code="MAIN", name="  ")


def test_department_create_with_opd_config_and_deactivate() -> None:
    branch_id = uuid4()
    head = uuid4()
    dept = Department.create(
        hospital_id=uuid4(),
        branch_id=branch_id,
        code="med",
        name=" Medicine ",
        department_type=" clinical ",
        head_user_id=head,
        opd_days=["mon", "MON", "fri"],
        operating_hours={"MON": "08:00-14:00"},
    )
    assert dept.code == "MED"
    assert dept.name == "Medicine"
    assert dept.department_type == "CLINICAL"
    assert dept.opd_days == ("MON", "FRI")
    assert dept.operating_hours == {"MON": "08:00-14:00"}
    assert dept.is_active
    dept.update(
        name="Internal Medicine",
        department_type=None,
        head_user_id=None,
        opd_days=("TUE",),
        operating_hours={"TUE": "09:00-13:00"},
    )
    assert dept.name == "Internal Medicine"
    assert dept.head_user_id is None
    dept.deactivate()
    assert dept.status == DepartmentStatus.INACTIVE
    assert not dept.is_active
    dept.reactivate()
    assert dept.is_active


def test_department_opd_validation() -> None:
    with pytest.raises(ValueError, match="Invalid OPD day"):
        validate_opd_days(["FUNDAY"])
    with pytest.raises(ValueError, match="day"):
        validate_operating_hours({"FUNDAY": "08:00-14:00"})
    with pytest.raises(ValueError, match="HH:MM"):
        validate_operating_hours({"MON": "8am-2pm"})
    with pytest.raises(ValueError, match="after start"):
        validate_operating_hours({"MON": "14:00-08:00"})
    with pytest.raises(ValueError, match="name"):
        Department.create(hospital_id=uuid4(), branch_id=uuid4(), code="X1", name=" ")


# ------------------------------------------------------------------ staff & doctors


def test_normalize_cnic() -> None:
    assert normalize_cnic("35202-1234567-1") == "3520212345671"
    assert normalize_cnic("35202 1234567 1") == "3520212345671"
    for bad in ("12345", "35202-1234567-11", "35202-12345ab-1"):
        with pytest.raises(ValueError, match="CNIC"):
            normalize_cnic(bad)


def test_validate_fee_rules() -> None:
    assert validate_fee(Decimal("1500")) == Decimal("1500.00")
    with pytest.raises(TypeError, match="Decimal"):
        validate_fee(1500.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="zero or positive"):
        validate_fee(Decimal("-0.01"))
    with pytest.raises(ValueError, match="two decimal"):
        validate_fee(Decimal("10.001"))
    with pytest.raises(ValueError, match="positive"):
        validate_fee(Decimal("NaN"))


def test_staff_create_and_update_and_deactivate() -> None:
    staff = Staff.create(
        hospital_id=uuid4(),
        branch_id=uuid4(),
        employee_no=" emp-001 ",
        full_name=" Dr Ayesha Khan ",
        phone=" 0300-0000000 ",
        email=" a@example.pk ",
        designation=" Consultant ",
        joining_date=TODAY,
        cnic="35202-1234567-1",
    )
    assert staff.employee_no == "EMP-001"
    assert staff.cnic_last4 == "5671"
    assert staff.full_name == "Dr Ayesha Khan"
    assert staff.status == StaffStatus.ACTIVE
    staff.update(
        full_name="Dr Ayesha Khan",
        department_id=None,
        phone=None,
        email=None,
        designation="Senior Consultant",
    )
    assert staff.designation == "Senior Consultant"
    staff.deactivate()
    assert staff.status == StaffStatus.INACTIVE
    with pytest.raises(ValueError, match="future"):
        Staff.create(
            hospital_id=uuid4(),
            branch_id=uuid4(),
            employee_no="EMP-002",
            full_name="Dr B",
            joining_date=datetime.now(UTC).date() + timedelta(days=1),
        )
    with pytest.raises(ValueError, match="employee_no"):
        Staff.create(hospital_id=uuid4(), branch_id=uuid4(), employee_no=" ", full_name="X")


def test_doctor_credential_status_boundaries() -> None:
    doctor = Doctor.create(
        staff_id=uuid4(),
        hospital_id=uuid4(),
        branch_id=uuid4(),
        registration_no=" pmc-123 ",
        credential_expiry=TODAY + timedelta(days=30),
        credential_alert_days=30,
    )
    assert doctor.registration_no == "PMC-123"
    assert doctor.credential_status(TODAY) == CredentialStatus.EXPIRING
    assert doctor.raise_credential_alert(TODAY)
    assert doctor.credential_status(TODAY - timedelta(days=1)) == CredentialStatus.VALID
    assert not doctor.raise_credential_alert(TODAY - timedelta(days=1))
    # Expiry day itself is still valid (expiring); the following day is expired.
    assert doctor.credential_status(TODAY + timedelta(days=30)) == CredentialStatus.EXPIRING
    expired_on = TODAY + timedelta(days=31)
    assert doctor.credential_status(expired_on) == CredentialStatus.EXPIRED
    assert doctor.raise_credential_alert(expired_on)


def test_doctor_update_validations() -> None:
    doctor = Doctor.create(
        staff_id=uuid4(),
        hospital_id=uuid4(),
        branch_id=uuid4(),
        registration_no="PMC-1",
        credential_expiry=TODAY,
        consultation_fee=Decimal("1200.00"),
    )
    doctor.update_credentials(
        registration_no="pmc-2",
        credential_expiry=TODAY + timedelta(days=10),
        specialty=" Cardiology ",
        qualification=None,
        consultation_fee=Decimal("1500.5"),
        credential_alert_days=15,
    )
    assert doctor.registration_no == "PMC-2"
    assert doctor.credential_alert_days == 15
    assert doctor.consultation_fee == Decimal("1500.50")
    assert doctor.credential_status(TODAY) == CredentialStatus.EXPIRING
    with pytest.raises(ValueError, match="alert_days"):
        doctor.update_credentials(
            registration_no="PMC-2",
            credential_expiry=TODAY,
            specialty=None,
            qualification=None,
            consultation_fee=Decimal("1"),
            credential_alert_days=0,
        )
    with pytest.raises(ValueError, match="registration_no"):
        doctor.update_credentials(
            registration_no="  ",
            credential_expiry=TODAY,
            specialty=None,
            qualification=None,
            consultation_fee=Decimal("1"),
        )
    with pytest.raises(ValueError, match="alert_days"):
        Doctor.create(
            staff_id=uuid4(),
            hospital_id=uuid4(),
            branch_id=uuid4(),
            registration_no="PMC-3",
            credential_expiry=TODAY,
            credential_alert_days=366,
        )
    doctor.deactivate()
    assert doctor.status == StaffStatus.INACTIVE


# ------------------------------------------------------------------ services & prices


def test_service_create_update_and_deactivate() -> None:
    dept = uuid4()
    service = Service.create(
        hospital_id=uuid4(),
        code="cons-opd",
        name=" OPD Consultation ",
        category=" consultation ",
        department_id=dept,
        description="  ",
        tax_applicable=True,
    )
    assert service.code == "CONS-OPD"
    assert service.category == "CONSULTATION"
    assert service.description is None
    assert service.tax_applicable
    service.update(
        name="Follow-up Consultation",
        category="OTHER",
        department_id=None,
        description="Follow-up visit",
        tax_applicable=False,
    )
    assert service.category == "OTHER"
    assert service.description == "Follow-up visit"
    service.deactivate()
    assert service.status == ServiceStatus.INACTIVE
    with pytest.raises(ValueError, match="category"):
        Service.create(hospital_id=uuid4(), code="X1", name="X", category="MAGIC")
    with pytest.raises(ValueError, match="name"):
        Service.create(hospital_id=uuid4(), code="X1", name=" ", category="LAB")


def test_validate_price_rules() -> None:
    assert validate_price(Decimal("0")) == Decimal("0.00")
    with pytest.raises(TypeError, match="Decimal"):
        validate_price(10.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="zero or positive"):
        validate_price(Decimal("-1"))
    with pytest.raises(ValueError, match="two decimal"):
        validate_price(Decimal("1.234"))
    with pytest.raises(ValueError, match="positive"):
        validate_price(Decimal("Infinity"))


def test_service_price_effective_interval_rules() -> None:
    price = ServicePrice.create(
        service_id=uuid4(),
        branch_id=uuid4(),
        payer_code=" self ",
        amount=Decimal("500"),
        effective_from=date(2026, 1, 1),
        reason=" Initial tariff ",
        created_by=None,
    )
    assert price.payer_code == "SELF"
    assert price.amount == Decimal("500.00")
    assert price.change_reason == "Initial tariff"
    assert price.is_effective_on(date(2026, 1, 1))
    assert not price.is_effective_on(date(2025, 12, 31))
    closed = price.closed_at(date(2026, 6, 1))
    assert closed.effective_to == date(2026, 6, 1)
    assert closed.is_effective_on(date(2026, 5, 31))
    assert not closed.is_effective_on(date(2026, 6, 1))
    with pytest.raises(ValueError, match="after"):
        price.closed_at(date(2026, 1, 1))
    with pytest.raises(ValueError, match="reason"):
        ServicePrice.create(
            service_id=uuid4(),
            branch_id=uuid4(),
            payer_code="SELF",
            amount=Decimal("1"),
            effective_from=date(2026, 1, 1),
            reason=" ",
            created_by=None,
        )
    with pytest.raises(ValueError, match="payer_code"):
        ServicePrice.create(
            service_id=uuid4(),
            branch_id=uuid4(),
            payer_code="self payer",
            amount=Decimal("1"),
            effective_from=date(2026, 1, 1),
            reason="x",
            created_by=None,
        )
    with pytest.raises(ValueError, match="effective_to"):
        ServicePrice(
            id=uuid4(),
            service_id=price.service_id,
            branch_id=price.branch_id,
            payer_code="SELF",
            amount=Decimal("1"),
            effective_from=date(2026, 2, 1),
            effective_to=date(2026, 2, 1),
        )
