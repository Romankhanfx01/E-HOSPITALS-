"""Identity domain package."""

from ehospital.modules.identity.domain.department import Department
from ehospital.modules.identity.domain.ports import (
    DepartmentRepository,
    LoginHistoryRepository,
    PermissionRepository,
    RoleRepository,
    SessionRepository,
    UserRepository,
    UserRoleRepository,
)
from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.user import User, UserStatus
from ehospital.modules.identity.domain.value_objects import (
    Email,
    FailedLoginAttempts,
    PasswordHash,
    Permission,
    RoleName,
    Username,
)

__all__ = [
    "User",
    "UserStatus",
    "Role",
    "Department",
    "Email",
    "Username",
    "PasswordHash",
    "FailedLoginAttempts",
    "Permission",
    "RoleName",
    "UserRepository",
    "RoleRepository",
    "UserRoleRepository",
    "PermissionRepository",
    "SessionRepository",
    "LoginHistoryRepository",
    "DepartmentRepository",
]
