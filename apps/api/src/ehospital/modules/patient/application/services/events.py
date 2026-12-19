"""Patient outbox event emission (versioned, PHI-free payloads)."""

from __future__ import annotations

from uuid import uuid4

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.patient.application.services.base import correlation_uuid
from ehospital.modules.patient.domain.patient import Patient
from ehospital.shared.outbox import EventEnvelope, OutboxRepository
from ehospital.shared.time import utc_now

AGGREGATE_TYPE = "patient"


def emit_patient_event(
    outbox: OutboxRepository | None,
    actor: ActingUser,
    event_type: str,
    patient: Patient,
    *,
    extra: dict[str, object] | None = None,
) -> None:
    """Append a transactional-outbox event that carries identifiers, not PHI."""
    if outbox is None:
        return
    payload: dict[str, object] = {
        "patient_id": str(patient.id),
        "mrn": patient.mrn.value,
        "status": patient.status.value,
        "version": patient.version,
    }
    if extra:
        payload.update(extra)
    outbox.append(
        EventEnvelope(
            event_id=uuid4(),
            event_type=event_type,
            version=1,
            occurred_at=utc_now(),
            actor=str(actor.user_id),
            hospital_id=patient.hospital_id,
            branch_id=patient.branch_id,
            aggregate_id=patient.id,
            correlation_id=correlation_uuid(actor),
            payload=payload,
            aggregate_type=AGGREGATE_TYPE,
        )
    )
