import pytest

from ehospital.shared.idempotency import IdempotencyStore, execute_once, validate_key


class FakeStore(IdempotencyStore):
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.reserved: set[str] = set()

    def try_reserve(self, key: str) -> bool:
        if key in self.values or key in self.reserved:
            return False
        self.reserved.add(key)
        return True

    def get(self, key: str) -> str | None:
        return self.values.get(key)

    def put(self, key: str, result: str) -> None:
        self.values[key] = result
        self.reserved.discard(key)


def test_replay_returns_original_result_without_reexecuting() -> None:
    store = FakeStore()
    calls: list[int] = []

    def operation() -> str:
        calls.append(1)
        return "receipt-1"

    assert execute_once(store, "payment-capture-1", operation) == "receipt-1"
    assert execute_once(store, "payment-capture-1", operation) == "receipt-1"
    assert len(calls) == 1


def test_duplicate_in_progress_request_is_rejected() -> None:
    store = FakeStore()

    def operation() -> str:
        return "receipt-1"

    assert execute_once(store, "k", operation) == "receipt-1"
    store.values.clear()  # simulate a second key holder that reserved but has not stored yet
    store.reserved.add("k")
    with pytest.raises(RuntimeError):
        execute_once(store, "k", operation)


@pytest.mark.parametrize("key", ["", "x" * 256])
def test_idempotency_key_validation(key: str) -> None:
    with pytest.raises(ValueError):
        validate_key(key)
