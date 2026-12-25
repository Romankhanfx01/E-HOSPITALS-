"""Pure domain tests for Phase 5 Radiology."""

from __future__ import annotations

import pytest

from ehospital.modules.radiology.domain import (
    RecordStatus,
    validate_status,
    validate_test_type,
)
from ehospital.modules.radiology.domain import TestType as RadiologyTestType
from ehospital.shared.errors import AppError


def test_valid_test_types() -> None:
    assert validate_test_type("XRAY") == RadiologyTestType.XRAY.value
    assert validate_test_type("ULTRASOUND") == RadiologyTestType.ULTRASOUND.value


@pytest.mark.parametrize("value", ["CT", "xray", "", "MRI"])
def test_invalid_test_type_raises_envelope_error(value: str) -> None:
    with pytest.raises(AppError) as exc:
        validate_test_type(value)
    assert exc.value.code == "RAD_INVALID_TEST_TYPE"
    assert exc.value.status_code == 422


def test_valid_statuses() -> None:
    for status in ("PENDING", "REPORTED", "REFUNDED"):
        assert validate_status(status) == RecordStatus(status).value


def test_invalid_status_raises_envelope_error() -> None:
    with pytest.raises(AppError) as exc:
        validate_status("DONE")
    assert exc.value.code == "RAD_INVALID_STATUS"
    assert exc.value.status_code == 422
