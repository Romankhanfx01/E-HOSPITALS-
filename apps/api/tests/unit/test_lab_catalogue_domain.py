"""Domain unit tests for the Phase 3.1 laboratory catalogue (LAB-001)."""

from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest

from ehospital.modules.lis.domain import (
    CatalogueStatus,
    ImportStatus,
    LabCatalogueImport,
    LabParameter,
    LabProfile,
    LabTest,
    ReferenceRange,
    validate_staged_entry,
)
from ehospital.shared.errors import AuthorizationError, ConflictError

HOSPITAL = uuid4()
TEST_ID = uuid4()
PARAM_ID = uuid4()


def test_lab_test_create_normalizes_and_validates() -> None:
    test = LabTest.create(
        hospital_id=HOSPITAL,
        code="  syn-cbc.01 ",
        name="  Complete Blood Count  ",
        category="hematology",
        loinc_code="58410-2",
        expected_tat_minutes=45,
    )
    assert test.code == "SYN-CBC.01"
    assert test.name == "Complete Blood Count"
    assert test.category.value == "HEMATOLOGY"
    assert test.loinc_code == "58410-2"
    assert test.status is CatalogueStatus.ACTIVE
    assert test.version == 1


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"code": "bad code!"}, "code"),
        ({"loinc_code": "58410"}, "loinc_code"),
        ({"loinc_code": "58410-22"}, "loinc_code"),
        ({"category": "UNKNOWN"}, "category"),
        ({"expected_tat_minutes": 0}, "expected_tat_minutes"),
        ({"name": "   "}, "name"),
    ],
)
def test_lab_test_create_rejects_invalid_fields(kwargs: dict[str, object], message: str) -> None:
    base: dict[str, object] = {
        "hospital_id": HOSPITAL,
        "code": "SYN-TEST",
        "name": "Synthetic Test",
    }
    base.update(kwargs)
    with pytest.raises(ValueError, match=message):
        LabTest.create(**base)  # type: ignore[arg-type]


def test_lab_test_update_and_deactivate_bump_version_and_forbid_immutable_fields() -> None:
    test = LabTest.create(hospital_id=HOSPITAL, code="SYN-A", name="Alpha")
    test.update(name="Beta", loinc_code="12345-6")
    assert test.name == "Beta"
    assert test.loinc_code == "12345-6"
    assert test.version == 2
    with pytest.raises(ValueError, match="immutable"):
        test.update(code="SYN-B")
    test.deactivate()
    assert test.status is CatalogueStatus.INACTIVE
    assert test.version == 3
    with pytest.raises(ValueError, match="already inactive"):
        test.deactivate()


def test_lab_profile_and_parameter_validation() -> None:
    profile = LabProfile.create(
        hospital_id=HOSPITAL, code="syn-panel", name="Synthetic Panel", category="panel"
    )
    assert profile.code == "SYN-PANEL"
    assert profile.category.value == "PANEL"
    numeric = LabParameter.create(
        lab_test_id=TEST_ID, code="glu", name="Glucose", data_type="NUMERIC"
    )
    assert numeric.decimal_precision == 2
    text = LabParameter.create(
        lab_test_id=TEST_ID, code="note", name="Comment", data_type="TEXT"
    )
    assert text.decimal_precision is None
    with pytest.raises(ValueError, match="only to NUMERIC"):
        LabParameter.create(
            lab_test_id=TEST_ID,
            code="bad",
            name="Bad",
            data_type="TEXT",
            decimal_precision=2,
        )


def test_reference_range_date_age_sex_matching_and_validation() -> None:
    window = ReferenceRange.create(
        parameter_id=PARAM_ID,
        effective_from=date(2026, 1, 1),
        age_min_days=0,
        age_max_days=365,
        sex="M",
        low_value=3.5,
        high_value=5.0,
        critical_low=2.0,
        critical_high=7.0,
    )
    assert window.sex == "M"
    assert window.matches(on_date=date(2026, 6, 1), age_days=100, sex="M")
    assert not window.matches(on_date=date(2025, 12, 31), age_days=100, sex="M")
    assert not window.matches(on_date=date(2026, 6, 1), age_days=400, sex="M")
    assert not window.matches(on_date=date(2026, 6, 1), age_days=100, sex="F")
    with pytest.raises(ValueError, match="effective_to"):
        ReferenceRange.create(
            parameter_id=PARAM_ID,
            effective_from=date(2026, 6, 1),
            effective_to=date(2026, 5, 1),
        )
    with pytest.raises(ValueError, match="age_max_days"):
        ReferenceRange.create(
            parameter_id=PARAM_ID,
            effective_from=date(2026, 1, 1),
            age_min_days=100,
            age_max_days=50,
        )
    with pytest.raises(ValueError, match="reference high"):
        ReferenceRange.create(
            parameter_id=PARAM_ID,
            effective_from=date(2026, 1, 1),
            low_value=10,
            high_value=5,
        )
    with pytest.raises(ValueError, match="invalid sex"):
        ReferenceRange.create(
            parameter_id=PARAM_ID,
            effective_from=date(2026, 1, 1),
            sex="X",
        )


def test_staged_entry_validation_and_import_sign_off_rules() -> None:
    entry = validate_staged_entry(
        {"kind": "test", "fields": {"code": "syn-glu", "name": "Glucose", "loinc_code": "12345-7"}}
    )
    assert entry["fields"]["code"] == "SYN-GLU"
    with pytest.raises(ValueError, match="restricted fields"):
        validate_staged_entry(
            {"kind": "test", "fields": {"code": "SYN", "name": "X", "hospital_id": str(HOSPITAL)}}
        )
    with pytest.raises(ValueError, match="loinc_code"):
        validate_staged_entry(
            {"kind": "test", "fields": {"code": "SYN", "name": "X", "loinc_code": "bad"}}
        )
    with pytest.raises(ValueError, match="requires lab_test_id or test_code"):
        validate_staged_entry({"kind": "parameter", "fields": {"code": "P", "name": "P"}})

    stager = uuid4()
    head = uuid4()
    record = LabCatalogueImport.stage(
        hospital_id=HOSPITAL,
        department_id=uuid4(),
        source_label="Synthetic CSV",
        payload=[entry],
        staged_by=stager,
    )
    assert record.status is ImportStatus.STAGED
    assert record.version == 1
    with pytest.raises(AuthorizationError, match="cannot approve their own"):
        record.approve(actor_user_id=stager, approval_note="checked", expected_version=1)
    with pytest.raises(ConflictError, match="concurrently"):
        record.approve(actor_user_id=head, approval_note="checked", expected_version=2)
    with pytest.raises(ValueError, match="approval_note is required"):
        record.approve(actor_user_id=head, approval_note="  ", expected_version=1)
    record.approve(actor_user_id=head, approval_note="Reviewed", expected_version=1)
    assert record.status is ImportStatus.APPROVED
    assert record.approved_by == head
    assert record.version == 2
    with pytest.raises(ValueError, match="only a STAGED"):
        record.reject(actor_user_id=head, reason="late", expected_version=2)
