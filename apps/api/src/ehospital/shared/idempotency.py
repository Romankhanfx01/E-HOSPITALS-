"""Replay-safe execution for payments, order submission and callbacks."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, TypeVar

T = TypeVar("T")

MAX_KEY_LENGTH = 255


def validate_key(key: str) -> str:
    if not key.strip() or len(key) > MAX_KEY_LENGTH:
        raise ValueError("Idempotency-Key must be non-empty and at most 255 characters")
    return key


class IdempotencyStore(Protocol):
    def try_reserve(self, key: str) -> bool: ...

    def get(self, key: str) -> str | None: ...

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
