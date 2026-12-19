"""TDD tests for Role and Permission domain entities."""

from uuid import uuid4

import pytest

from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.value_objects import Permission, RoleName


class TestRole:
    def test_create_role_with_name_and_description(self) -> None:
        role = Role.create(
            name=RoleName("super_admin"),
            description="Full system access",
            hospital_id=uuid4(),
        )
        assert role.name.value == "super_admin"
        assert role.description == "Full system access"
        assert role.hospital_id is not None
        assert role.is_system_role is False
        assert role.permissions == set()

    def test_create_system_role(self) -> None:
        role = Role.create(
            name=RoleName("doctor"),
            description="Medical doctor",
            hospital_id=uuid4(),
            is_system_role=True,
        )
        assert role.is_system_role is True

    def test_role_adds_permission(self) -> None:
        role = Role.create(
            name=RoleName("doctor"),
            description="Medical doctor",
            hospital_id=uuid4(),
        )
        perm = Permission("patient:read")
        role.add_permission(perm)
        assert perm in role.permissions

    def test_role_removes_permission(self) -> None:
        role = Role.create(
            name=RoleName("doctor"),
            description="Medical doctor",
            hospital_id=uuid4(),
        )
        perm = Permission("patient:read")
        role.add_permission(perm)
        role.remove_permission(perm)
        assert perm not in role.permissions

    def test_role_replaces_permissions(self) -> None:
        role = Role.create(
            name=RoleName("doctor"),
            description="Medical doctor",
            hospital_id=uuid4(),
        )
        role.set_permissions({Permission("patient:read"), Permission("patient:write")})
        assert role.permissions == {Permission("patient:read"), Permission("patient:write")}

    def test_role_has_permission_check(self) -> None:
        role = Role.create(
            name=RoleName("doctor"),
            description="Medical doctor",
            hospital_id=uuid4(),
        )
        role.add_permission(Permission("patient:read"))
        assert role.has_permission("patient:read") is True
        assert role.has_permission("patient:write") is False


class TestPermission:
    def test_valid_permissions(self) -> None:
        assert Permission("patient:read").value == "patient:read"
        assert Permission("appointment:create").value == "appointment:create"
        assert Permission("billing:invoice_approve").value == "billing:invoice_approve"

    def test_invalid_permissions_rejected(self) -> None:
        with pytest.raises(ValueError):
            Permission("")
        with pytest.raises(ValueError):
            Permission("patient")
        with pytest.raises(ValueError):
            Permission("Patient:Read")  # must be lowercase
        with pytest.raises(ValueError):
            Permission("patient:read:extra")

    def test_permission_resource_and_action_properties(self) -> None:
        perm = Permission("patient:read")
        assert perm.resource == "patient"
        assert perm.action == "read"


class TestRoleName:
    def test_valid_role_names(self) -> None:
        assert RoleName("super_admin").value == "super_admin"
        assert RoleName("hospital_admin").value == "hospital_admin"
        assert RoleName("doctor").value == "doctor"

    def test_invalid_role_names_rejected(self) -> None:
        with pytest.raises(ValueError):
            RoleName("")
        with pytest.raises(ValueError):
            RoleName("Super Admin")  # spaces and caps not allowed
        with pytest.raises(ValueError):
            RoleName("doctor@hospital")  # special chars not allowed
