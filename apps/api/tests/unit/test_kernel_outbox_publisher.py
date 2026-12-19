from datetime import UTC, datetime
from uuid import uuid4

import pytest

from ehospital.integration.outbox_publisher import publish_pending
from ehospital.shared.outbox import EventEnvelope


class FakeOutbox:
    def __init__(self, events: list[EventEnvelope], processed: bool = False) -> None:
        self.events = events
        self.published: list[str] = []
        self.processed: list[tuple[str, str]] = []
        self.already_processed = processed
        self.released: list[str] = []

    def append(self, event: EventEnvelope) -> None:
        self.events.append(event)

    def claim_batch(self, limit: int) -> list[EventEnvelope]:
        return self.events[:limit]

    def mark_published(self, event_id: object) -> None:
        self.published.append(str(event_id))

    def record_processed(self, event_id: object, consumer: str) -> bool:
        self.processed.append((str(event_id), consumer))
        return not self.already_processed

    def release_processed(self, event_id: object, consumer: str) -> None:
        self.released.append(str(event_id))


def event() -> EventEnvelope:
    return EventEnvelope(
        event_id=uuid4(),
        event_type="SampleCollected",
        version=1,
        occurred_at=datetime.now(UTC),
        actor=str(uuid4()),
        hospital_id=uuid4(),
        branch_id=uuid4(),
        aggregate_id=uuid4(),
        correlation_id=str(uuid4()),
        payload={},
    )


def test_publish_pending_marks_and_records_each_event() -> None:
    first, second = event(), event()
    repo = FakeOutbox([first, second])
    sent: list[str] = []
    count = publish_pending(repo, lambda item: sent.append(item.event_type), limit=10)
    assert count == 2
    assert sent == ["SampleCollected", "SampleCollected"]
    assert len(repo.published) == 2
    assert len(repo.processed) == 2


def test_already_processed_event_is_not_published_again() -> None:
    repo = FakeOutbox([event()], processed=True)
    sent: list[str] = []
    publish_pending(repo, lambda item: sent.append(item.event_type))
    assert not sent
    # The row is still marked published so it is no longer claimed on retry.
    assert len(repo.published) == 1


def test_failed_publish_releases_reservation() -> None:
    repo = FakeOutbox([event()])

    def failing_publish(item: EventEnvelope) -> None:
        raise RuntimeError("provider down")

    with pytest.raises(RuntimeError):
        publish_pending(repo, failing_publish)
    assert repo.released
    assert not repo.published
