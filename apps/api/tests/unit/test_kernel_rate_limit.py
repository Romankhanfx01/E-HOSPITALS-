"""TDD tests for the fixed-window rate limiter (AUTH-010)."""

from ehospital.shared.rate_limit import InMemoryRateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_allows_requests_within_limit() -> None:
    clock = FakeClock()
    limiter = InMemoryRateLimiter(limit=3, window_seconds=60, clock=clock)
    assert limiter.allow("client-1") is True
    assert limiter.allow("client-1") is True
    assert limiter.allow("client-1") is True


def test_blocks_request_over_limit() -> None:
    clock = FakeClock()
    limiter = InMemoryRateLimiter(limit=3, window_seconds=60, clock=clock)
    for _ in range(3):
        assert limiter.allow("client-1") is True
    assert limiter.allow("client-1") is False


def test_window_resets_after_expiry() -> None:
    clock = FakeClock()
    limiter = InMemoryRateLimiter(limit=2, window_seconds=60, clock=clock)
    assert limiter.allow("client-1") is True
    assert limiter.allow("client-1") is True
    assert limiter.allow("client-1") is False
    clock.advance(61)
    assert limiter.allow("client-1") is True


def test_keys_are_independent() -> None:
    clock = FakeClock()
    limiter = InMemoryRateLimiter(limit=1, window_seconds=60, clock=clock)
    assert limiter.allow("client-1") is True
    assert limiter.allow("client-2") is True
    assert limiter.allow("client-1") is False
