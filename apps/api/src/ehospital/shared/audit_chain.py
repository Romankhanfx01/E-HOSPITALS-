"""Hash-chain primitives for append-only audit evidence (AUD-002).

The authoritative chain is computed in PostgreSQL by migration 0006 so an
application caller cannot forge it. This module mirrors the same primitive in
pure Python for offline export verification and unit tests: every row commits to
its predecessor, so changing any historical row breaks the chain.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any
from uuid import UUID

GENESIS_HASH = "0" * 64
"""The virtual predecessor of the first audit row."""


def canonical_payload(
    *,
    action: str,
    entity_type: str,
    entity_id: UUID | None,
    actor: UUID,
    hospital: UUID,
    branch: UUID,
    correlation: UUID,
    reason: str | None,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    occurred_at: datetime | None,
) -> str:
    """Reproduce the DB ``audit_canonical_payload`` tail (migration 0006).

    The PostgreSQL function takes ``p_prev`` as its first field; this helper
    returns every field *after* it so that
    ``chain_hash(prev_hash, canonical_payload(...))`` is byte-for-byte the
    digest the DB trigger stores in ``row_hash``. Field order, ``''`` for NULL
    and the UTC microsecond timestamp must stay in sync with the SQL function.
    """

    def text(value: object) -> str:
        return "" if value is None else str(value)

    def js(value: dict[str, Any] | None) -> str:
        if value is None:
            return ""
        # PG jsonb::text uses sorted keys, no trailing spaces and `": "`/`", "`.
        return json.dumps(value, sort_keys=True, separators=(", ", ": "), ensure_ascii=False)

    stamp = ""
    if occurred_at is not None:
        stamp = occurred_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")

    return "|".join(
        (
            text(action),
            text(entity_type),
            text(entity_id),
            text(actor),
            text(hospital),
            text(branch),
            text(correlation),
            text(reason),
            js(before),
            js(after),
            stamp,
        )
    )


def chain_hash(prev_hash: str, payload: str) -> str:
    """Commit to both the previous row hash and this row's canonical payload."""
    return sha256(f"{prev_hash}|{payload}".encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class ChainRow:
    prev_hash: str
    row_hash: str
    payload: str


def build_chain(payloads: Iterable[str]) -> list[ChainRow]:
    """Build a validated chain from ordered canonical payloads."""
    previous = GENESIS_HASH
    rows: list[ChainRow] = []
    for payload in payloads:
        digest = chain_hash(previous, payload)
        rows.append(ChainRow(prev_hash=previous, row_hash=digest, payload=payload))
        previous = digest
    return rows


def verify_chain(rows: Iterable[ChainRow]) -> bool:
    """Return True only when every link and digest is intact and in order."""
    previous = GENESIS_HASH
    for row in rows:
        if row.prev_hash != previous:
            return False
        if chain_hash(previous, row.payload) != row.row_hash:
            return False
        previous = row.row_hash
    return True
