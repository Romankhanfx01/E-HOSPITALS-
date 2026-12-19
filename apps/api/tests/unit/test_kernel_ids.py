from uuid import UUID

import pytest

from ehospital.shared.ids import new_id, parse_id


def test_new_id_is_unique_uuid4() -> None:
    first = new_id()
    assert isinstance(first, UUID)
    assert first.version == 4
    assert first != new_id()


def test_parse_id_accepts_canonical_uuid() -> None:
    value = "123e4567-e89b-12d3-a456-426614174000"
    assert parse_id(value) == UUID(value)


def test_parse_id_rejects_non_uuid() -> None:
    with pytest.raises(ValueError):
        parse_id("not-a-uuid")
