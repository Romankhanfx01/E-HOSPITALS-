from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from ehospital.modules.clinical.domain.prescription import (  # noqa: E501
    InteractionStatus,
    Prescription,
    PrescriptionItem,
    SafetyResult,
)


def item(ingredient="amoxicillin"):
    return PrescriptionItem.create(
        medicine_id=uuid4(),
        active_ingredient=ingredient,
        dose="500 mg",
        route="oral",
        frequency="TID",
        duration_days=5,
        prescribed_quantity="15",
        instructions=None,
    )  # noqa: E501


def draft():
    return Prescription.draft(
        hospital_id=uuid4(),
        branch_id=uuid4(),
        consultation_id=uuid4(),
        patient_id=uuid4(),
        prescriber_id=uuid4(),
        valid_from=date(2026, 12, 20),
        valid_until=date(2026, 12, 25),
        items=(item(),),
    )  # noqa: E501


def test_finalization_blocks_allergy_conflict():
    with pytest.raises(ValueError, match="safety"):
        draft().finalize(
            actor_id=uuid4(),
            now=datetime.now(UTC),
            safety=SafetyResult(("amoxicillin",), (), InteractionStatus.NOT_CHECKED, "unavailable"),
        )  # noqa: E501


def test_finalization_is_immutable():
    p = draft().finalize(
        actor_id=uuid4(),
        now=datetime.now(UTC),
        safety=SafetyResult((), (), InteractionStatus.NOT_CHECKED, "unavailable"),
    )  # noqa: E501
    with pytest.raises(ValueError, match="already finalized"):
        p.finalize(
            actor_id=uuid4(),
            now=datetime.now(UTC),
            safety=SafetyResult((), (), InteractionStatus.NOT_CHECKED, "unavailable"),
        )  # noqa: E501


def test_unavailable_interaction_is_not_checked():
    p = draft().finalize(
        actor_id=uuid4(),
        now=datetime.now(UTC),
        safety=SafetyResult((), (), InteractionStatus.NOT_CHECKED, "No provider"),
    )  # noqa: E501
    assert p.safety is not None and p.safety.interaction_status is InteractionStatus.NOT_CHECKED
