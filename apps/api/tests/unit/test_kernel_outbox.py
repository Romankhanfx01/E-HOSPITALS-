from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from ehospital.shared.outbox import EventEnvelope


def build_envelope(**overrides: object) -> EventEnvelope:
    values: dict[str, object] = {
        "event_id": uuid4(),
        "event_type": "SampleCollected",
        "version": 1,
        "occurred_at": datetime.now(UTC),
        "actor": str(uuid4()),
        "hospital_id": uuid4(),
        "branch_id": uuid4(),
        "aggregate_id": uuid4(),
        "correlation_id": str(uuid4()),
        "payload": {"sample_id": str(uuid4())},
    }
    values.update(overrides)
    return EventEnvelope(**values)  # type: ignore[arg-type]


def test_envelope_has_all_required_fields() -> None:
    event = build_envelope()
    assert isinstance(event.event_id, UUID)
    assert event.version == 1
    assert event.payload["sample_id"]


@pytest.mark.parametrize(
    "field,value", [("correlation_id", ""), ("correlation_id", "req-1"), ("actor", "user-1")]
)
def test_envelope_rejects_invalid_identifiers(field: str, value: str) -> None:
    with pytest.raises(ValueError):
        build_envelope(**{field: value})


def test_envelope_rejects_zero_version() -> None:
    with pytest.raises(ValueError):
        build_envelope(version=0)
