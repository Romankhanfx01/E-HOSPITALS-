from uuid import uuid4

import pytest

from ehospital.shared.correlation import get_correlation_id, new_correlation_id, set_correlation_id


def test_new_correlation_id_is_unique_string() -> None:
    first = new_correlation_id()
    assert isinstance(first, str) and first
    assert first != new_correlation_id()


def test_set_and_get_correlation_id() -> None:
    value = str(uuid4())
    assert set_correlation_id(value) == value
    assert get_correlation_id() == value


def test_set_correlation_id_rejects_untrusted_text() -> None:
    with pytest.raises(ValueError):
        set_correlation_id("req-42")


def test_set_correlation_id_generates_when_empty() -> None:
    assert set_correlation_id()
