"""Replay-safe execution for payments, order submission and callbacks."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Protocol, TypeVar

T = TypeVar("T")

MAX_KEY_LENGTH = 255


class IdempotencyConflictError(Exception):
    """The same idempotency key was reused with a different request payload."""


def validate_key(key: str) -> str:
    if not key.strip() or len(key) > MAX_KEY_LENGTH:
        raise ValueError("Idempotency-Key must be non-empty and at most 255 characters")
    return key


def request_fingerprint(payload: object) -> str:
    """Stable SHA-256 over the request body so replays cannot change intent."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyStore(Protocol):
    def try_reserve(self, key: str) -> bool: ...

    def get(self, key: str) -> str | None: ...

    def put(self, key: str, result: str) -> None: ...


class BoundIdempotencyStore(Protocol):
    def try_reserve_bound(self, key: str, request_hash: str) -> bool: ...

    def get_bound(self, key: str) -> tuple[str | None, str | None]: ...

    def put(self, key: str, result: str) -> None: ...


def execute_once(store: IdempotencyStore, key: str, operation: Callable[[], str]) -> str:
    """Run an operation at most once per key.

    The key is reserved atomically before the operation, so two concurrent callers
    cannot both execute it. A caller that loses the race either gets the stored
    result or fails closed while the winner is still working.
    """
    validated = validate_key(key)
    if not store.try_reserve(validated):
        result = store.get(validated)
        if result is None:
            raise RuntimeError("A request with this Idempotency-Key is still in progress")
        return result
    result = operation()
    store.put(validated, result)
    return result


def execute_once_bound(
    store: BoundIdempotencyStore,
    key: str,
    request_hash: str,
    operation: Callable[[], str],
) -> str:
    """Run an operation at most once per key and reject payload substitution."""
    validated = validate_key(key)
    if store.try_reserve_bound(validated, request_hash):
        result = operation()
        store.put(validated, result)
        return result
    stored_result, stored_hash = store.get_bound(validated)
    if stored_result is None:
        raise RuntimeError("A request with this Idempotency-Key is still in progress")
    if stored_hash != request_hash:
        raise IdempotencyConflictError(
            "Idempotency-Key was already used with a different request payload"
        )
    return stored_result
