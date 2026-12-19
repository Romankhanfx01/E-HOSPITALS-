"""Pure domain tests for Patient value objects and the aggregate (REC-001, REC-008)."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from ehospital.modules.patient.domain.patient import Patient
from ehospital.modules.patient.domain.value_objects import (
    CNIC,
    MRN,
    BreakGlassEvent,
    ConsentFlags,
    PatientStatus,
)
from patient_fakes import BRANCH, HOSPITAL, make_mrn, make_patient


def test_mrn_format_has_valid_check_digit_and_round_trips() -> None:
    mrn = MRN.format("HOSP", 2026, 42)
    assert re.fullmatch(r"HOSP-2026-00042\d", mrn.value)
    parsed = MRN.parse(mrn.value)
    assert parsed.value == mrn.value
    assert parsed.hospital_code == "HOSP"
    assert parsed.year == 2026
    assert parsed.sequence == 42


def test_mrn_rejects_tampered_check_digit() -> None:
    mrn = MRN.format("HOSP", 2026, 7)
    sequence, check = mrn.value[-6:-1], mrn.value[-1]
    wrong = str((int(check) + 1) % 10)
    with pytest.raises(ValueError, match="check digit"):
        MRN.parse(f"HOSP-2026-{sequence}{wrong}")


def test_mrn_rejects_non_positive_sequence_and_bad_code() -> None:
    with pytest.raises(ValueError, match="sequence"):
        MRN.format("HOSP", 2026, 0)
    with pytest.raises(ValueError, match="Hospital code"):
        MRN.format("H-!", 2026, 1)


def test_cnic_normalizes_formats_and_masks() -> None:
    cnic = CNIC.normalize("35202-1234567-9")
    assert cnic.value == "3520212345679"
    assert cnic.formatted == "35202-1234567-9"
    assert cnic.masked_last4() == "5679"
    assert str(cnic) == "35202-1234567-9"


def test_cnic_rejects_wrong_length() -> None:
    with pytest.raises(ValueError, match="13 digits"):
        CNIC.normalize("35202-123456")


def test_minor_detection_uses_dob_then_estimated_age() -> None:
    adult = make_patient(full_name="Adult", date_of_birth=date(1990, 1, 1))
    minor = make_patient(full_name="Minor", date_of_birth=date.today() - timedelta(days=1000))
    estimated_minor = make_patient(
        full_name="Minor", estimated_age=12, is_temporary=True, date_of_birth=None
    )
    assert adult.is_minor is False
    assert minor.is_minor is True
    assert estimated_minor.is_minor is True
    assert estimated_minor.display_age() == "~12 years"
    assert adult.display_age(date(2026, 1, 1)) == "36 years"


def test_consent_flags_validate_boolean_types() -> None:
    ConsentFlags(True, True, False, True).validate()
    with pytest.raises(ValueError, match="must be a boolean"):
        ConsentFlags("yes", False, False, False).validate()  # type: ignore[arg-type]


def test_patient_requires_dob_unless_temporary_with_estimated_age() -> None:
    with pytest.raises(ValueError, match="Date of birth is required"):
        Patient.create(
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            mrn=make_mrn(HOSPITAL, 2),
            full_name="No identity",
            gender="U",
        )
    temporary = Patient.create(
        hospital_id=HOSPITAL,
        branch_id=BRANCH,
        mrn=make_mrn(HOSPITAL, 3),
        full_name="Unknown emergency patient",
        gender="U",
        status=PatientStatus.TEMPORARY,
        estimated_age=40,
        is_temporary=True,
        temporary_notes="Distinguishing mark on left arm",
    )
    assert temporary.status is PatientStatus.TEMPORARY
    assert temporary.temporary_notes == "Distinguishing mark on left arm"


def test_demographic_edits_are_immutable_and_bump_version() -> None:
    original = make_patient(full_name="Original Name")
    edited = original.with_demographics(
        full_name="Updated Name",
        father_name=None,
        mobile_last4="9999",
        cnic_last4=None,
        city="Lahore",
        address=None,
        guardian_name=None,
        guardian_relation=None,
    )
    assert original.full_name == "Original Name" and original.version == 1
    assert edited.full_name == "Updated Name" and edited.version == 2
    assert edited.city == "Lahore" and edited.id == original.id
    merged = edited.mark_merged()
    assert merged.status is PatientStatus.MERGED and merged.version == 3
    assert edited.status is PatientStatus.ACTIVE


def test_break_glass_requires_reason_and_is_time_limited() -> None:
    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    with pytest.raises(ValueError, match="reason"):
        BreakGlassEvent.open(
            hospital_id=HOSPITAL,
            patient_id=uuid4(),
            actor_user_id=uuid4(),
            reason="  ",
            window_minutes=30,
            now=now,
        )
    event = BreakGlassEvent.open(
        hospital_id=HOSPITAL,
        patient_id=uuid4(),
        actor_user_id=uuid4(),
        reason="Emergency treatment",
        window_minutes=30,
        now=now,
    )
    assert event.is_active(now)
    assert event.is_active(now + timedelta(minutes=29))
    assert not event.is_active(now + timedelta(minutes=30))
