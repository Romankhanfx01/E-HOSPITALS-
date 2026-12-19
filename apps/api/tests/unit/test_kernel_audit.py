from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest

from ehospital.shared.audit import REASON_MAX_LENGTH, AuditEvent, sanitize_audit_reason
from ehospital.shared.audit_chain import (
    GENESIS_HASH,
    ChainRow,
    build_chain,
    canonical_payload,
    chain_hash,
    verify_chain,
)


def sample_event(**overrides: object) -> AuditEvent:
    values: dict[str, object] = {
        "actor": str(uuid4()),
        "action": "invoice:approve_discount",
        "entity_type": "invoices",
        "entity_id": uuid4(),
        "before": {"discount": 0},
        "after": {"discount": 10},
        "reason": "policy limit",
        "correlation_id": str(uuid4()),
        "hospital_id": uuid4(),
        "branch_id": uuid4(),
    }
    values.update(overrides)
    return AuditEvent(**values)  # type: ignore[arg-type]


def test_audit_event_records_actor_reason_and_scope() -> None:
    event = sample_event()
    assert event.reason == "policy limit"
    assert event.before == {"discount": 0}


def test_audit_event_requires_a_reason_for_override() -> None:
    with pytest.raises(ValueError):
        sample_event(action="allergy:override", reason="")


def test_audit_reason_is_phi_scrubbed_and_bounded() -> None:
    raw = "corrected CNIC 35202-1234567-9 and mobile 0301-2345678 for doctor@example.com"
    reason = sanitize_audit_reason(raw)
    assert reason is not None
    assert "35202-1234567-9" not in reason
    assert "0301-2345678" not in reason
    assert "doctor@example.com" not in reason
    assert "[CNIC_REDACTED]" in reason
    assert "[PHONE_REDACTED]" in reason
    assert "[EMAIL_REDACTED]" in reason
    # Bounded before the immutable append, and idempotent on re-sanitisation.
    assert len(sanitize_audit_reason("x" * (REASON_MAX_LENGTH + 50)) or "") == (
        REASON_MAX_LENGTH + len("...[TRUNCATED]")
    )
    assert sanitize_audit_reason(sanitize_audit_reason(raw)) == sanitize_audit_reason(raw)


def test_audit_event_scrubs_reason_at_the_write_boundary() -> None:
    event = sample_event(reason="updated CNIC 35202-1234567-9 by mistake")
    assert event.reason is not None
    assert "35202-1234567-9" not in event.reason


def test_audit_event_requires_uuid_actor_and_correlation_id() -> None:
    with pytest.raises(ValueError):
        sample_event(actor="user-1")
    with pytest.raises(ValueError):
        sample_event(correlation_id="req-1")


def test_hash_chain_commits_each_row_to_its_predecessor() -> None:
    rows = build_chain(["event-1", "event-2", "event-3"])
    assert len(rows) == 3
    assert rows[0].prev_hash == GENESIS_HASH
    assert rows[1].prev_hash == rows[0].row_hash
    assert rows[2].prev_hash == rows[1].row_hash
    assert verify_chain(rows) is True


def test_hash_chain_detects_edited_payload_and_reordered_rows() -> None:
    rows = build_chain(["event-1", "event-2", "event-3"])
    edited = [
        ChainRow(r.prev_hash, r.row_hash, r.payload + "!") if i == 1 else r
        for i, r in enumerate(rows)
    ]
    assert verify_chain(edited) is False
    assert verify_chain(list(reversed(rows))) is False
    assert verify_chain([]) is True


def _payload(**overrides: object) -> str:
    values: dict[str, object] = {
        "action": "patient:update",
        "entity_type": "patients",
        "entity_id": uuid4(),
        "actor": uuid4(),
        "hospital": uuid4(),
        "branch": uuid4(),
        "correlation": uuid4(),
        "reason": "policy limit",
        "before": {"version": 1},
        "after": {"version": 2},
        "occurred_at": datetime(2026, 12, 19, 10, 30, 15, 123456, tzinfo=UTC),
    }
    values.update(overrides)
    return canonical_payload(**values)  # type: ignore[arg-type]


def test_canonical_payload_field_order_matches_sql_function() -> None:
    tail = _payload(
        action="invoice:approve_discount",
        entity_type="invoices",
        entity_id=None,
        actor=None,
        hospital=None,
        branch=None,
        correlation=None,
        reason=None,
        before=None,
        after=None,
        occurred_at=None,
    )
    # NULL fields collapse to '' and no Python sentinel leaks into the payload.
    assert tail == "invoice:approve_discount|invoices" + "|" * 9
    assert "None" not in tail
    # A populated row keeps the documented action -> ... -> occurred order.
    full = _payload()
    parts = full.split("|")
    assert parts[0] == "patient:update"
    assert parts[1] == "patients"
    assert parts[-3] == '{"version": 1}'
    assert parts[-2] == '{"version": 2}'
    assert parts[-1] == "2026-12-19T10:30:15.123456"


def test_chain_hash_reproduces_db_row_hash_from_canonical_payload() -> None:
    prev = GENESIS_HASH
    tail = _payload()
    # The DB stores digest(prev || '|' || canonical_tail, 'sha256').
    assert chain_hash(prev, tail) == sha256(f"{prev}|{tail}".encode()).hexdigest()
    rows = build_chain([_payload(reason="first"), _payload(reason="second")])
    assert verify_chain(rows) is True
    edited = [
        ChainRow(
            r.prev_hash,
            r.row_hash,
            r.payload.replace("first", "tampered"),
        )
        if i == 0
        else r
        for i, r in enumerate(rows)
    ]
    assert verify_chain(edited) is False


def test_chain_hash_is_deterministic_and_length_stable() -> None:
    first = chain_hash(GENESIS_HASH, "payload")
    assert first == chain_hash(GENESIS_HASH, "payload")
    assert first != chain_hash(GENESIS_HASH, "other")
    assert len(first) == 64
