"""Identity HTTP routes."""

from __future__ import annotations

import ipaddress
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ehospital.modules.identity.api.dependencies import (
    CurrentUser,
    get_audit_writer,
    get_auth_service,
    get_current_user,
    get_db,
    get_department_repo,
    get_login_history_repo,
    get_permission_repo,
    get_role_repo,
    get_session_repo,
    get_user_repo,
    get_user_role_repo,
    require_permissions,
)
from ehospital.modules.identity.api.schemas import (
    BeginTOTPEnrollmentRequest,
    ChangePasswordRequest,
    CreateUserRequest,
    LoginHistoryResponse,
    LoginRequest,
    MessageResponse,
    RefreshRequest,
    ResetPasswordRequest,
    RoleRequest,
    RoleResponse,
    SessionResponse,
    SetPermissionsRequest,
    TokenResponse,
    TOTPDisableRequest,
    TOTPEnrollmentResponse,
    TOTPEnrollRequest,
    UserResponse,
)
from ehospital.modules.identity.application.actor import ActingUser
from ehospital.modules.identity.application.commands import (
    AdminResetPasswordCommand,
    BeginTOTPEnrollmentCommand,
    ChangePasswordCommand,
    CreateRoleCommand,
    CreateUserCommand,
    DeactivateUserCommand,
    DisableTOTPCommand,
    EnrollTOTPCommand,
    LoginCommand,
    LogoutCommand,
    RefreshTokenCommand,
    RevokeAllSessionsCommand,
    UnlockUserCommand,
)
from ehospital.modules.identity.application.errors import AuthorizationError, NotFoundError
from ehospital.modules.identity.application.services.access_admin_service import RoleAdminService
from ehospital.modules.identity.application.services.auth_service import (
    AuthenticationError,
    AuthService,
    RateLimitExceededError,
)
from ehospital.modules.identity.application.services.user_service import UserService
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
from ehospital.modules.identity.domain.user import User
from ehospital.shared.audit import AuditWriter
from ehospital.shared.errors import AppError
from ehospital.shared.rate_limit import RateLimiter

router = APIRouter(prefix="/api/v1", tags=["identity"])


def auth_error(exc: AuthenticationError) -> AppError:
    return AppError("AUTHENTICATION_FAILED", str(exc), status_code=401)


def _client_ip(request: Request) -> str | None:
    # Starlette resolves X-Forwarded-For when uvicorn runs with proxy headers.
    host = request.client.host if request.client else None
    if host is None:
        return None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        # Non-IP host (e.g. TestClient's "testclient"); do not cast to inet.
        return None
    return host


def _user_response(user: User, roles: list[str] | None = None) -> UserResponse:
    return UserResponse(
        id=user.id,
        username=user.username.value,
        email=user.email.value,
        full_name=user.full_name,
        status=user.status.value,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        has_totp=user.has_totp(),
        must_change_password=user.must_change_password,
        roles=roles or [],
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _actor(current: CurrentUser) -> ActingUser:
    return current.to_actor()


def _as_str(value: object) -> str | None:
    return str(value) if value is not None else None


@router.post("/auth/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    auth: AuthService = Depends(get_auth_service),
    session: Session = Depends(get_db),
) -> TokenResponse:
    try:
        pair = auth.login(
            LoginCommand(
                username_or_email=payload.username_or_email,
                password=payload.password,
                ip_address=_client_ip(request),
                user_agent=request.headers.get("User-Agent"),
                totp_code=payload.totp_code,
                hospital_id=payload.hospital_id,
            )
        )
    except RateLimitExceededError as exc:
        session.commit()  # persist failure history before raising
        raise AppError("RATE_LIMITED", str(exc), status_code=429) from exc
    except AuthenticationError as exc:
        session.commit()  # persist lockout counter, login history and audit rows
        raise auth_error(exc) from exc
    return TokenResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        access_expires_at=pair.access_expires_at,
        refresh_expires_at=pair.refresh_expires_at,
        session_id=pair.session_id,
        warnings=list(pair.warnings),
        must_change_password=pair.must_change_password,
    )


@router.post("/auth/refresh", response_model=TokenResponse)
def refresh(
    payload: RefreshRequest,
    request: Request,
    auth: AuthService = Depends(get_auth_service),
    session: Session = Depends(get_db),
) -> TokenResponse:
    try:
        pair = auth.refresh_token(
            RefreshTokenCommand(
                refresh_token=payload.refresh_token,
                ip_address=_client_ip(request),
                user_agent=request.headers.get("User-Agent"),
            )
        )
    except AuthenticationError as exc:
        session.commit()  # persist reuse-revocation and audit rows
        raise auth_error(exc) from exc
    return TokenResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        access_expires_at=pair.access_expires_at,
        refresh_expires_at=pair.refresh_expires_at,
        session_id=pair.session_id,
        must_change_password=pair.must_change_password,
    )


@router.post("/auth/logout", response_model=MessageResponse)
def logout(
    current: CurrentUser = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    auth.logout(LogoutCommand(current.session_id, ""))
    return MessageResponse(message="Signed out")


@router.get("/auth/sessions", response_model=list[SessionResponse])
def list_sessions(
    current: CurrentUser = Depends(get_current_user),
    session_repo: SessionRepository = Depends(get_session_repo),
) -> list[SessionResponse]:
    sessions = session_repo.get_user_sessions(current.user_id)
    return [
        SessionResponse(
            id=UUID(str(s["id"])),
            user_id=UUID(str(s["user_id"])),
            user_agent=_as_str(s.get("user_agent")),
            ip_address=_as_str(s.get("ip_address")),
            created_at=s["created_at"],  # type: ignore[arg-type]
            expires_at=s["expires_at"],  # type: ignore[arg-type]
            last_used_at=s.get("last_used_at"),  # type: ignore[arg-type]
        )
        for s in sessions
    ]


@router.post("/auth/sessions/revoke-all", response_model=MessageResponse)
def revoke_all_sessions(
    current: CurrentUser = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    count = auth.revoke_all_sessions(RevokeAllSessionsCommand(current.user_id, current.user_id))
    return MessageResponse(message=f"Revoked {count} session(s)")


@router.get("/auth/me", response_model=UserResponse)
def me(
    current: CurrentUser = Depends(get_current_user),
    user_repo: UserRepository = Depends(get_user_repo),
    user_role_repo: UserRoleRepository = Depends(get_user_role_repo),
    department_repo: DepartmentRepository = Depends(get_department_repo),
) -> UserResponse:
    user = user_repo.get(current.user_id)
    if user is None:
        raise AppError("NOT_FOUND", "User not found", status_code=404)
    roles = [r.name.value for r in user_role_repo.get_user_roles(current.user_id)]
    response = _user_response(user, roles)
    # Navigation is permission-filtered from the server's DB-resolved set, never
    # from a client-side role table (Stack §5).
    response.permissions = sorted(current.permissions)
    response.departments = list(
        department_repo.list_user_departments(current.hospital_id, current.user_id)
    )
    return response


@router.post("/auth/totp/enroll/begin", response_model=TOTPEnrollmentResponse)
def begin_totp_enrollment(
    payload: BeginTOTPEnrollmentRequest,
    request: Request,
    auth: AuthService = Depends(get_auth_service),
    session: Session = Depends(get_db),
) -> TOTPEnrollmentResponse:
    """Pre-authentication TOTP provisioning for privileged users without TOTP."""
    try:
        dto = auth.begin_totp_enrollment(
            BeginTOTPEnrollmentCommand(
                username_or_email=payload.username_or_email,
                password=payload.password,
                hospital_id=payload.hospital_id,
                ip_address=_client_ip(request),
                user_agent=request.headers.get("User-Agent"),
            )
        )
    except RateLimitExceededError as exc:
        session.commit()
        raise AppError("RATE_LIMITED", str(exc), status_code=429) from exc
    except AuthenticationError as exc:
        session.commit()
        raise auth_error(exc) from exc
    return TOTPEnrollmentResponse(secret=dto.secret, qr_code_uri=dto.qr_code_uri)


@router.post("/auth/totp/enroll", response_model=TOTPEnrollmentResponse)
def enroll_totp(
    payload: TOTPEnrollRequest,
    current: CurrentUser = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
) -> TOTPEnrollmentResponse:
    try:
        dto = auth.enroll_totp(
            EnrollTOTPCommand(
                user_id=current.user_id,
                password=payload.password,
                totp_code=payload.totp_code,
            )
        )
    except AuthenticationError as exc:
        raise AppError("AUTHENTICATION_FAILED", str(exc), status_code=400) from exc
    return TOTPEnrollmentResponse(secret=dto.secret, qr_code_uri=dto.qr_code_uri)


@router.post("/auth/totp/disable", response_model=MessageResponse)
def disable_totp(
    payload: TOTPDisableRequest,
    current: CurrentUser = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    try:
        auth.disable_totp(
            DisableTOTPCommand(
                user_id=current.user_id,
                password=payload.password,
                totp_code=payload.totp_code,
            )
        )
    except AuthenticationError as exc:
        raise AppError("AUTHENTICATION_FAILED", str(exc), status_code=400) from exc
    return MessageResponse(message="TOTP disabled")


def _password_rate_limited(request: Request) -> None:
    """AUTH-010: throttle password-change and password-reset attempts per client IP."""
    limiter: RateLimiter | None = getattr(request.app.state, "password_rate_limiter", None)
    if limiter is not None and not limiter.allow(f"password:{_client_ip(request) or 'unknown'}"):
        raise AppError("RATE_LIMITED", "Too many password attempts; try again later", 429)


@router.post("/auth/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
    session: Session = Depends(get_db),
) -> MessageResponse:
    _password_rate_limited(request)
    try:
        auth.change_password(
            ChangePasswordCommand(
                user_id=current.user_id,
                current_password=payload.current_password,
                new_password=payload.new_password,
            )
        )
    except AuthenticationError as exc:
        session.commit()
        raise AppError("INVALID_PASSWORD", str(exc), status_code=400) from exc
    except ValueError as exc:
        raise AppError("WEAK_PASSWORD", str(exc), status_code=400) from exc
    return MessageResponse(message="Password changed")


@router.post("/users", response_model=UserResponse, status_code=201)
def create_user(
    payload: CreateUserRequest,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("user:manage")),
    audit_writer: AuditWriter = Depends(get_audit_writer),
    user_repo: UserRepository = Depends(get_user_repo),
    role_repo: RoleRepository = Depends(get_role_repo),
    user_role_repo: UserRoleRepository = Depends(get_user_role_repo),
    department_repo: DepartmentRepository = Depends(get_department_repo),
) -> UserResponse:
    service = UserService(
        user_repo=user_repo,
        user_role_repo=user_role_repo,
        role_repo=role_repo,
        audit_writer=audit_writer,
        department_repo=department_repo,
    )
    try:
        # Tenant scope is derived from the authenticated principal, never the payload.
        user = service.create_user(
            CreateUserCommand(
                username=payload.username,
                email=payload.email,
                full_name=payload.full_name,
                password=payload.password,
                hospital_id=current.hospital_id,
                branch_id=payload.branch_id,
                roles=payload.roles,
                department_id=payload.department_id,
            ),
            _actor(current),
        )
    except AuthorizationError as exc:
        raise AppError("FORBIDDEN", str(exc), status_code=403) from exc
    except ValueError as exc:
        raise AppError("USER_CREATE_FAILED", str(exc), status_code=400) from exc
    return _user_response(user, payload.roles)


@router.get("/users", response_model=list[UserResponse])
def list_users(
    branch_id: UUID | None = None,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("user:manage")),
    user_repo: UserRepository = Depends(get_user_repo),
    user_role_repo: UserRoleRepository = Depends(get_user_role_repo),
) -> list[UserResponse]:
    users = user_repo.list_by_hospital(hospital_id=current.hospital_id, branch_id=branch_id)
    return [
        _user_response(u, [r.name.value for r in user_role_repo.get_user_roles(u.id)])
        for u in users
    ]


@router.get("/users/{user_id}", response_model=UserResponse)
def get_user(
    user_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("user:manage")),
    user_repo: UserRepository = Depends(get_user_repo),
    user_role_repo: UserRoleRepository = Depends(get_user_role_repo),
) -> UserResponse:
    user = user_repo.get(user_id)
    if user is None or user.hospital_id != current.hospital_id:
        raise AppError("NOT_FOUND", "User not found", status_code=404)
    roles = [r.name.value for r in user_role_repo.get_user_roles(user_id)]
    return _user_response(user, roles)


def _user_service(
    audit_writer: AuditWriter,
    user_repo: UserRepository,
    user_role_repo: UserRoleRepository,
    role_repo: RoleRepository,
    session_repo: SessionRepository,
) -> UserService:
    return UserService(
        user_repo=user_repo,
        user_role_repo=user_role_repo,
        role_repo=role_repo,
        audit_writer=audit_writer,
        session_repo=session_repo,
    )


@router.post("/users/{user_id}/deactivate", response_model=UserResponse)
def deactivate_user(
    user_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("user:manage")),
    audit_writer: AuditWriter = Depends(get_audit_writer),
    user_repo: UserRepository = Depends(get_user_repo),
    role_repo: RoleRepository = Depends(get_role_repo),
    user_role_repo: UserRoleRepository = Depends(get_user_role_repo),
    session_repo: SessionRepository = Depends(get_session_repo),
) -> UserResponse:
    service = _user_service(audit_writer, user_repo, user_role_repo, role_repo, session_repo)
    try:
        user = service.deactivate_user(
            DeactivateUserCommand(user_id, current.user_id), _actor(current)
        )
    except NotFoundError as exc:
        raise AppError("NOT_FOUND", str(exc), status_code=404) from exc
    except AuthorizationError as exc:
        raise AppError("FORBIDDEN", str(exc), status_code=403) from exc
    return _user_response(user)


@router.post("/users/{user_id}/unlock", response_model=UserResponse)
def unlock_user(
    user_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("user:manage")),
    audit_writer: AuditWriter = Depends(get_audit_writer),
    user_repo: UserRepository = Depends(get_user_repo),
    role_repo: RoleRepository = Depends(get_role_repo),
    user_role_repo: UserRoleRepository = Depends(get_user_role_repo),
) -> UserResponse:
    service = UserService(
        user_repo=user_repo,
        user_role_repo=user_role_repo,
        role_repo=role_repo,
        audit_writer=audit_writer,
    )
    try:
        user = service.unlock_user(UnlockUserCommand(user_id, current.user_id), _actor(current))
    except NotFoundError as exc:
        raise AppError("NOT_FOUND", str(exc), status_code=404) from exc
    except AuthenticationError as exc:
        raise AppError("UNLOCK_FAILED", str(exc), status_code=400) from exc
    except ValueError as exc:
        raise AppError("UNLOCK_FAILED", str(exc), status_code=400) from exc
    return _user_response(user)


@router.post("/users/{user_id}/reset-password", response_model=MessageResponse)
def admin_reset_password(
    user_id: UUID,
    payload: ResetPasswordRequest,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("user:manage")),
    session: Session = Depends(get_db),
    auth: AuthService = Depends(get_auth_service),
    user_repo: UserRepository = Depends(get_user_repo),
) -> MessageResponse:
    _password_rate_limited(request)
    target = user_repo.get(user_id)
    if target is None or target.hospital_id != current.hospital_id:
        raise AppError("NOT_FOUND", "User not found", status_code=404)
    try:
        auth.admin_reset_password(
            AdminResetPasswordCommand(user_id, payload.new_password, current.user_id)
        )
    except ValueError as exc:
        raise AppError("WEAK_PASSWORD", str(exc), status_code=400) from exc
    except AuthenticationError as exc:
        raise AppError("NOT_FOUND", str(exc), status_code=404) from exc
    return MessageResponse(message="Password reset")


@router.get("/users/{user_id}/login-history", response_model=list[LoginHistoryResponse])
def login_history(
    user_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("user:manage")),
    user_repo: UserRepository = Depends(get_user_repo),
    history_repo: LoginHistoryRepository = Depends(get_login_history_repo),
) -> list[LoginHistoryResponse]:
    target = user_repo.get(user_id)
    if target is None or target.hospital_id != current.hospital_id:
        raise AppError("NOT_FOUND", "User not found", status_code=404)
    records = history_repo.get_user_history(user_id)
    return [
        LoginHistoryResponse(
            id=int(str(r["id"])),
            user_id=UUID(str(r["user_id"])) if r.get("user_id") else None,
            success=bool(r["success"]),
            ip_address=_as_str(r.get("ip_address")),
            user_agent=_as_str(r.get("user_agent")),
            mfa_used=bool(r["mfa_used"]),
            failure_reason=_as_str(r.get("failure_reason")),
            occurred_at=r["occurred_at"],  # type: ignore[arg-type]
        )
        for r in records
    ]


def _role_admin(
    audit_writer: AuditWriter,
    role_repo: RoleRepository,
    permission_repo: PermissionRepository,
) -> RoleAdminService:
    return RoleAdminService(
        role_repo=role_repo,
        permission_repo=permission_repo,
        audit_writer=audit_writer,
    )


def _role_response(role: Role) -> RoleResponse:
    return RoleResponse(
        id=role.id,
        name=role.name.value,
        description=role.description,
        hospital_id=role.hospital_id,
        is_system_role=role.is_system_role,
        permissions=sorted(p.value for p in role.permissions),
    )


@router.post("/roles", response_model=RoleResponse, status_code=201)
def create_role(
    payload: RoleRequest,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("role:manage")),
    audit_writer: AuditWriter = Depends(get_audit_writer),
    role_repo: RoleRepository = Depends(get_role_repo),
    permission_repo: PermissionRepository = Depends(get_permission_repo),
) -> RoleResponse:
    service = _role_admin(audit_writer, role_repo, permission_repo)
    try:
        role = service.create_role(
            CreateRoleCommand(
                name=payload.name,
                description=payload.description,
                hospital_id=current.hospital_id,
                is_system_role=payload.is_system_role,
            ),
            _actor(current),
        )
    except AuthorizationError as exc:
        raise AppError("FORBIDDEN", str(exc), status_code=403) from exc
    except ValueError as exc:
        raise AppError("ROLE_CREATE_FAILED", str(exc), status_code=400) from exc
    return _role_response(role)


@router.get("/roles", response_model=list[RoleResponse])
def list_roles(
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("role:manage")),
    role_repo: RoleRepository = Depends(get_role_repo),
) -> list[RoleResponse]:
    roles = role_repo.list_by_hospital(current.hospital_id)
    return [_role_response(r) for r in roles]


@router.put("/roles/{role_id}/permissions", response_model=RoleResponse)
def set_role_permissions(
    role_id: UUID,
    payload: SetPermissionsRequest,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("role:manage")),
    audit_writer: AuditWriter = Depends(get_audit_writer),
    role_repo: RoleRepository = Depends(get_role_repo),
    permission_repo: PermissionRepository = Depends(get_permission_repo),
) -> RoleResponse:
    service = _role_admin(audit_writer, role_repo, permission_repo)
    try:
        role = service.set_role_permissions(role_id, payload.permissions, _actor(current))
    except NotFoundError as exc:
        raise AppError("NOT_FOUND", str(exc), status_code=404) from exc
    except AuthorizationError as exc:
        raise AppError("FORBIDDEN", str(exc), status_code=403) from exc
    except ValueError as exc:
        raise AppError("INVALID_PERMISSION", str(exc), status_code=400) from exc
    return _role_response(role)


@router.get("/permissions", response_model=list[str])
def list_permissions(
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("role:manage")),
    permission_repo: PermissionRepository = Depends(get_permission_repo),
) -> list[str]:
    return [p.value for p in permission_repo.get_all_permissions()]


@router.post("/roles/{role_id}/users/{user_id}", response_model=MessageResponse)
def assign_role(
    role_id: UUID,
    user_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("user:manage", "role:manage")),
    audit_writer: AuditWriter = Depends(get_audit_writer),
    user_repo: UserRepository = Depends(get_user_repo),
    role_repo: RoleRepository = Depends(get_role_repo),
    user_role_repo: UserRoleRepository = Depends(get_user_role_repo),
    session_repo: SessionRepository = Depends(get_session_repo),
) -> MessageResponse:
    service = _user_service(audit_writer, user_repo, user_role_repo, role_repo, session_repo)
    try:
        service.assign_role(user_id, role_id, _actor(current))
    except NotFoundError as exc:
        raise AppError("NOT_FOUND", str(exc), status_code=404) from exc
    except AuthorizationError as exc:
        raise AppError("FORBIDDEN", str(exc), status_code=403) from exc
    return MessageResponse(message="Role assigned")


@router.delete("/roles/{role_id}/users/{user_id}", response_model=MessageResponse)
def revoke_role(
    role_id: UUID,
    user_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    _: None = Depends(require_permissions("user:manage", "role:manage")),
    audit_writer: AuditWriter = Depends(get_audit_writer),
    user_repo: UserRepository = Depends(get_user_repo),
    role_repo: RoleRepository = Depends(get_role_repo),
    user_role_repo: UserRoleRepository = Depends(get_user_role_repo),
    session_repo: SessionRepository = Depends(get_session_repo),
) -> MessageResponse:
    service = _user_service(audit_writer, user_repo, user_role_repo, role_repo, session_repo)
    try:
        service.revoke_role(user_id, role_id, _actor(current))
    except NotFoundError as exc:
        raise AppError("NOT_FOUND", str(exc), status_code=404) from exc
    except AuthorizationError as exc:
        raise AppError("FORBIDDEN", str(exc), status_code=403) from exc
    return MessageResponse(message="Role revoked")
