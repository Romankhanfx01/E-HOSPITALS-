"""Radiology domain rules (pure functions)."""

from __future__ import annotations

from enum import StrEnum

from ehospital.shared.errors import AppError


class TestType(StrEnum):
    XRAY = "XRAY"
    ULTRASOUND = "ULTRASOUND"


class RecordStatus(StrEnum):
    PENDING = "PENDING"
    REPORTED = "REPORTED"
    REFUNDED = "REFUNDED"


VALID_TEST_TYPES = {t.value for t in TestType}
VALID_STATUSES = {s.value for s in RecordStatus}


def validate_test_type(test_type: str) -> str:
    if test_type not in VALID_TEST_TYPES:
        raise AppError("RAD_INVALID_TEST_TYPE", "test_type must be XRAY or ULTRASOUND", 422)
    return test_type


def validate_status(status: str) -> str:
    if status not in VALID_STATUSES:
        raise AppError("RAD_INVALID_STATUS", "invalid radiology status", 422)
    return status
