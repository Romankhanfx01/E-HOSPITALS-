"""Repository ports (interfaces) for the Identity domain."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from uuid import UUID

from ehospital.modules.identity.domain.department import Department
from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.user import User, UserStatus
from ehospital.modules.identity.domain.value_objects import Email, Permission, RoleName, Username


class UserRepository(ABC):
    """Port for user persistence."""

    @abstractmethod
    def add(self, user: User) -> None:
        """Add a new user."""
        ...

    @abstractmethod
    def get(self, user_id: UUID) -> User | None:
        """Get user by ID."""
        ...

    @abstractmethod
    def get_by_username(self, username: Username, hospital_id: UUID | None = None) -> User | None:
        """Get user by username, optionally scoped to a hospital."""
        ...

    @abstractmethod
    def get_by_email(self, email: Email, hospital_id: UUID | None = None) -> User | None:
        """Get user by email, optionally scoped to a hospital."""
        ...

    @abstractmethod
    def list_by_hospital(
        self,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: UserStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[User]:
        """List users in a hospital/branch."""
        ...

    @abstractmethod
    def save(self, user: User) -> None:
        """Save changes to an existing user."""
        ...


class RoleRepository(ABC):
    """Port for role persistence."""

    @abstractmethod
    def add(self, role: Role) -> None:
        """Add a new role."""
        ...

    @abstractmethod
    def get(self, role_id: UUID) -> Role | None:
        """Get role by ID."""
        ...

    @abstractmethod
    def get_by_name(self, name: RoleName, hospital_id: UUID) -> Role | None:
        """Get a role by name within a hospital (roles are per-tenant)."""
        ...

    @abstractmethod
    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Role]:
        """List roles owned by a hospital."""
        ...

    @abstractmethod
    def save(self, role: Role) -> None:
        """Save changes to an existing role."""
        ...


class UserRoleRepository(ABC):
    """Port for user-role assignments."""

    @abstractmethod
    def assign(self, user_id: UUID, role_id: UUID) -> None:
        """Assign a role to a user."""
        ...

    @abstractmethod
    def revoke(self, user_id: UUID, role_id: UUID) -> None:
        """Revoke a role from a user."""
        ...

    @abstractmethod
    def get_user_roles(self, user_id: UUID) -> Sequence[Role]:
        """Get all roles for a user."""
        ...

    @abstractmethod
    def get_role_users(self, role_id: UUID) -> Sequence[User]:
        """Get all users with a role."""
        ...

    @abstractmethod
    def has_role(self, user_id: UUID, role_name: RoleName) -> bool:
        """Check if user has a specific role."""
        ...


class PermissionRepository(ABC):
    """Port for permission management."""

    @abstractmethod
    def get_all_permissions(self) -> Sequence[Permission]:
        """Get all defined permissions."""
        ...

    @abstractmethod
    def get_by_codes(self, codes: set[str]) -> set[Permission]:
        """Return the subset of ``codes`` that exist in the permission catalogue."""
        ...

    @abstractmethod
    def role_id_by_code(self, code: str, hospital_id: UUID) -> UUID | None:
        """Resolve a role code to its ID within a hospital."""
        ...

    @abstractmethod
    def get_role_permissions(self, role_id: UUID) -> set[Permission]:
        """Get permissions for a role."""
        ...

    @abstractmethod
    def set_role_permissions(self, role_id: UUID, permissions: set[Permission]) -> None:
        """Set permissions for a role (replace). Unknown codes raise ValueError."""
        ...


class SessionRepository(ABC):
    """Port for session management."""

    @abstractmethod
    def create_session(
        self,
        session_id: UUID,
        user_id: UUID,
        refresh_token_hash: str,
        user_agent: str | None,
        ip_address: str | None,
        expires_at: int,  # unix timestamp
    ) -> UUID:
        """Create a new session with the given ID, return the session ID."""
        ...

    @abstractmethod
    def get_session(self, session_id: UUID) -> dict[str, object] | None:
        """Get session by ID."""
        ...

    @abstractmethod
    def touch_session(self, session_id: UUID) -> None:
        """Record activity on a session (extends the idle window)."""
        ...

    @abstractmethod
    def get_user_sessions(
        self, user_id: UUID, idle_timeout_minutes: int = 30
    ) -> Sequence[dict[str, object]]:
        """Get all active sessions for a user."""
        ...

    @abstractmethod
    def revoke_session(self, session_id: UUID, reason: str = "logout") -> bool:
        """Revoke a session with a reason. Returns True if it was active."""
        ...

    @abstractmethod
    def revoke_user_sessions(self, user_id: UUID, reason: str = "user_deactivated") -> int:
        """Revoke all sessions for a user with a reason. Returns count."""
        ...

    @abstractmethod
    def rotate_refresh_token(
        self,
        session_id: UUID,
        old_refresh_token_hash: str,
        new_refresh_token_hash: str,
        new_expires_at: int,
        idle_timeout_minutes: int = 30,
    ) -> str:
        """Atomically rotate a refresh token.

        Returns ``"rotated"`` on success, ``"reused"`` when a valid session
        exists but the presented hash does not match (the whole session family
        is revoked before returning), or ``"invalid"`` when the session is
        missing, revoked, expired, or idle-timed-out.
        """
        ...

    @abstractmethod
    def validate_refresh_token(
        self,
        session_id: UUID,
        refresh_token_hash: str,
        idle_timeout_minutes: int = 30,
    ) -> bool:
        """Validate a refresh token against the live session."""
        ...


class LoginHistoryRepository(ABC):
    """Port for login history."""

    @abstractmethod
    def record_login(
        self,
        user_id: UUID | None,
        success: bool,
        ip_address: str | None,
        user_agent: str | None,
        mfa_used: bool,
        failure_reason: str | None = None,
    ) -> None:
        """Record a login attempt."""
        ...

    @abstractmethod
    def get_user_history(
        self,
        user_id: UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[dict[str, object]]:
        """Get login history for a user."""
        ...


class DepartmentRepository(ABC):
    """Port for department management."""

    @abstractmethod
    def add(self, department: Department) -> None:
        """Add a department."""
        ...

    @abstractmethod
    def get(self, department_id: UUID) -> Department | None:
        """Get department by ID."""
        ...

    @abstractmethod
    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Department]:
        """List departments in a hospital."""
        ...

    @abstractmethod
    def assign_user_department(
        self,
        hospital_id: UUID,
        user_id: UUID,
        department_id: UUID,
        assigned_by: UUID | None,
    ) -> None:
        """Assign a user to a department in the same hospital."""
        ...

    @abstractmethod
    def list_user_departments(self, hospital_id: UUID, user_id: UUID) -> Sequence[str]:
        """Return the names of the user's departments in this hospital."""
        ...
