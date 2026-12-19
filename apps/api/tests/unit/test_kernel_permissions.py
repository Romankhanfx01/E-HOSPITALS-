import pytest

from ehospital.shared.permissions import Permission


def test_permission_parses_resource_action() -> None:
    permission = Permission.parse("invoice:approve_discount")
    assert permission.resource == "invoice"
    assert permission.action == "approve_discount"
    assert str(permission) == "invoice:approve_discount"


@pytest.mark.parametrize("value", ["", "invoice", ":", "invoice:", ":approve", "a:b:c"])
def test_permission_rejects_malformed_values(value: str) -> None:
    with pytest.raises(ValueError):
        Permission.parse(value)
