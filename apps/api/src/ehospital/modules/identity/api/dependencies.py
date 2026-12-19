"""FastAPI dependencies for the Identity module."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from uuid import UUID, uuid4

import jwt
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ehospital.config import get_settings
from ehospital.modules.identity.application.actor import ActingUser
from ehospital.modules.identity.application.services.auth_service import (
    AuthenticationError,
    AuthService,
)
from ehospital.modules.identity.application.services.session_policy import is_session_active
from ehospital.modules.identity.infrastructure.department_repository import PgDepartmentRepository
from ehospital.modules.identity.infrastructure.login_history_repository import (
    PgLoginHistoryRepository,
)
from ehospital.modules.identity.infrastructure.permission_repository import PgPermissionRepository
from ehospital.modules.identity.infrastructure.role_repository import PgRoleRepository
from ehospital.modules.identity.infrastructure.session_repository import PgSessionRepository
from ehospital.modules.identity.infrastructure.user_repository import PgUserRepository
from ehospital.modules.identity.infrastructure.user_role_repository import PgUserRoleRepository
from ehospital.shared.audit import AuditEvent, AuditWriter
from ehospital.shared.audit_store import PgAuditWriter
from ehospital.shared.correlation import get_correlation_id
from ehospital.shared.errors import AppError
from ehospital.shared.time import utc_now


def _correlation_uuid() -> str:
    value = get_correlation_id()
    try:
        UUID(value)
    except ValueError:
        return str(uuid4())
    return value


def get_db(request: Request) -> Iterator[Session]:
    """Yield a DB session, committing on success and rolling back on error."""
    factory = request.app.state.session_factory
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_auth_service(request: Request, session: Session = Depends(get_db)) -> AuthService:
    settings = get_settings()
    return AuthService(
        user_repo=PgUserRepository(session),
        session_repo=PgSessionRepository(session),
        login_history_repo=PgLoginHistoryRepository(session),
        user_role_repo=PgUserRoleRepository(session),
        rate_limiter=request.app.state.login_rate_limiter,
        audit_writer=PgAuditWriter(session),
        idle_timeout_minutes=settings.session_idle_timeout_minutes,
        absolute_session_hours=settings.session_absolute_hours,
    )


def get_user_repo(session: Session = Depends(get_db)) -> PgUserRepository:
    return PgUserRepository(session)


def get_role_repo(session: Session = Depends(get_db)) -> PgRoleRepository:
    return PgRoleRepository(session)


def get_permission_repo(session: Session = Depends(get_db)) -> PgPermissionRepository:
    return PgPermissionRepository(session)


def get_user_role_repo(session: Session = Depends(get_db)) -> PgUserRoleRepository:
    return PgUserRoleRepository(session)


def get_session_repo(session: Session = Depends(get_db)) -> PgSessionRepository:
    return PgSessionRepository(session)


def get_audit_writer(session: Session = Depends(get_db)) -> AuditWriter:
    return PgAuditWriter(session)


def get_login_history_repo(session: Session = Depends(get_db)) -> PgLoginHistoryRepository:
    return PgLoginHistoryRepository(session)


def get_department_repo(session: Session = Depends(get_db)) -> PgDepartmentRepository:
    return PgDepartmentRepository(session)


class CurrentUser:
    """Authenticated principal resolved from the access token and live DB state."""

    def __init__(
        self,
        user_id: UUID,
        session_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        roles: list[str],
        permissions: frozenset[str],
        must_change_password: bool = False,
    ) -> None:
        self.user_id = user_id
        self.session_id = session_id
        self.hospital_id = hospital_id
        self.branch_id = branch_id
        self.roles = roles
        self.permissions = permissions
        self.must_change_password = must_change_password

    def to_actor(self) -> ActingUser:
        return ActingUser(
            user_id=self.user_id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            roles=frozenset(self.roles),
            permissions=self.permissions,
            correlation_id=_correlation_uuid(),
        )


def get_current_user(
    request: Request,
    session_repo: PgSessionRepository = Depends(get_session_repo),
    permission_repo: PgPermissionRepository = Depends(get_permission_repo),
    user_role_repo: PgUserRoleRepository = Depends(get_user_role_repo),
    user_repo: PgUserRepository = Depends(get_user_repo),
) -> CurrentUser:
    """Validate the bearer token against the live session and DB-side roles."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise AppError("UNAUTHENTICATED", "Authentication required", status_code=401)
    token = header[7:]

    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])
    except jwt.InvalidTokenError as exc:
        raise AppError("UNAUTHENTICATED", "Invalid or expired token", status_code=401) from exc
    if payload.get("type") != "access":
        raise AppError("UNAUTHENTICATED", "Invalid token type", status_code=401)
    try:
        session_id = UUID(payload["session_id"])
        user_id = UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise AppError("UNAUTHENTICATED", "Malformed token", status_code=401) from exc

    session = session_repo.get_session(session_id)
    if not session or not is_session_active(
        session, utc_now(), settings.session_idle_timeout_minutes
    ):
        raise AppError("UNAUTHENTICATED", "Session has expired or been revoked", status_code=401)

    user = user_repo.get(user_id)
    if user is None or not user.can_login():
        raise AppError("UNAUTHENTICATED", "Account is not active", status_code=401)

    # Roles are re-read from the database on every request so role revocations
    # and permission changes take effect immediately (M4).
    roles = [role.name.value for role in user_role_repo.get_user_roles(user.id)]
    hospital_id = user.hospital_id
    branch_id = user.branch_id
    granted: set[str] = set()
    for role in roles:
        role_id = permission_repo.role_id_by_code(role, hospital_id)
        if role_id:
            granted |= {p.value for p in permission_repo.get_role_permissions(role_id)}
    permissions = frozenset(granted)

    session_repo.touch_session(session_id)

    request.state.user_id = user_id
    request.state.session_id = session_id
    request.state.roles = roles
    request.state.hospital_id = hospital_id
    request.state.branch_id = branch_id
    request.state.permissions = permissions
    request.state.must_change_password = user.must_change_password

    return CurrentUser(
        user_id=user_id,
        session_id=session_id,
        hospital_id=hospital_id,
        branch_id=branch_id,
        roles=roles,
        permissions=permissions,
        must_change_password=user.must_change_password,
    )


def enforce_permission(
    request: Request,
    codes: Sequence[str],
    audit_writer: AuditWriter,
) -> None:
    """Raise 403 and audit an access denial when any required permission is missing."""
    granted: set[str] = set(getattr(request.state, "permissions", set()))
    missing = [code for code in codes if code not in granted]
    if not missing:
        return
    user_id = getattr(request.state, "user_id", None)
    hospital_id = getattr(request.state, "hospital_id", None)
    branch_id = getattr(request.state, "branch_id", None)
    path = getattr(getattr(request, "url", None), "path", "")
    audit_writer.append(
        AuditEvent(
            actor=str(user_id or UUID(int=0)),
            action="access:denied",
            entity_type="permission",
            entity_id=None,
            before=None,
            after={"required": list(codes), "missing": missing, "path": path},
            reason=f"missing permission: {', '.join(missing)}",
            correlation_id=_correlation_uuid(),
            hospital_id=hospital_id or UUID(int=0),
            branch_id=branch_id or UUID(int=0),
        )
    )
    raise AppError("FORBIDDEN", "Permission denied", status_code=403)


def require_permissions(*codes: str) -> Callable[..., None]:
    """Dependency factory that checks required permissions server-side."""

    def dependency(
        request: Request,
        session: Session = Depends(get_db),
        audit_writer: AuditWriter = Depends(get_audit_writer),
    ) -> None:
        if getattr(request.state, "must_change_password", False):
            raise AppError(
                "PASSWORD_CHANGE_REQUIRED",
                "Password change required before continuing",
                status_code=403,
            )
        try:
            enforce_permission(request, codes, audit_writer)
        except AppError:
            # Persist the access:denied audit row even though the request fails.
            session.commit()
            raise

    return dependency


__all__ = [
    "get_db",
    "get_auth_service",
    "get_user_repo",
    "get_role_repo",
    "get_permission_repo",
    "get_user_role_repo",
    "get_session_repo",
    "get_audit_writer",
    "get_login_history_repo",
    "get_department_repo",
    "get_current_user",
    "require_permissions",
    "enforce_permission",
    "CurrentUser",
    "AuthService",
    "AuthenticationError",
]
