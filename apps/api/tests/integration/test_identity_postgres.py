"""Identity PostgreSQL integration tests (require a migrated real database).

These tests prove the guarantees that in-memory doubles cannot: commit/rollback
semantics for lockout counters, audit rows and refresh-reuse revocation, tenant
scoping in SQL, per-hospital role uniqueness and permission-catalogue validation.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ehospital.modules.identity.application.commands import LoginCommand, RefreshTokenCommand
from ehospital.modules.identity.application.services.auth_service import (
    AuthenticationError,
    AuthService,
)
from ehospital.modules.identity.domain.role import Role
from ehospital.modules.identity.domain.user import User, UserStatus
from ehospital.modules.identity.domain.value_objects import (
    Email,
    PasswordHash,
    Permission,
    RoleName,
    Username,
)
from ehospital.modules.identity.infrastructure.login_history_repository import (
    PgLoginHistoryRepository,
)
from ehospital.modules.identity.infrastructure.permission_repository import PgPermissionRepository
from ehospital.modules.identity.infrastructure.role_repository import PgRoleRepository
from ehospital.modules.identity.infrastructure.session_repository import PgSessionRepository
from ehospital.modules.identity.infrastructure.user_repository import PgUserRepository
from ehospital.modules.identity.infrastructure.user_role_repository import PgUserRoleRepository
from ehospital.shared.audit_store import PgAuditWriter

pytestmark = pytest.mark.integration

PASSWORD = "SecurePass123"


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    import os

    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL is not set")
    eng = create_engine(url)
    try:
        with eng.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        pytest.skip("PostgreSQL is unavailable in this environment")
    api_root = Path(__file__).resolve().parents[2]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "migrations"))
    command.upgrade(config, "head")
    yield eng
    eng.dispose()


def _tenant(engine: Engine) -> tuple[UUID, UUID]:
    """Create a synthetic hospital + branch and return their IDs."""
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        hospital = conn.execute(
            text(
                "INSERT INTO ehospital.hospitals (code, name) "
                "VALUES (:code, :name) RETURNING hospital_id"
            ),
            {"code": f"H-{suffix}", "name": f"Hospital {suffix}"},
        ).scalar_one()
        branch = conn.execute(
            text(
                "INSERT INTO ehospital.branches (hospital_id, code, name) "
                "VALUES (:hospital_id, :code, :name) RETURNING branch_id"
            ),
            {"hospital_id": hospital, "code": f"B-{suffix}", "name": f"Branch {suffix}"},
        ).scalar_one()
    return UUID(str(hospital)), UUID(str(branch))


def _auth_service(session: Session) -> AuthService:
    return AuthService(
        user_repo=PgUserRepository(session),
        session_repo=PgSessionRepository(session),
        login_history_repo=PgLoginHistoryRepository(session),
        user_role_repo=PgUserRoleRepository(session),
        audit_writer=PgAuditWriter(session),
    )


def _user(hospital_id: UUID, branch_id: UUID, username: str, email: str) -> User:
    return User.create(
        username=username,
        email=Email(email),
        full_name="Synthetic User",
        password_hash=PasswordHash.from_plain(PASSWORD),
        hospital_id=hospital_id,
        branch_id=branch_id,
        must_change_password=False,
    )


def test_migration_0003_schema_contract(engine: Engine) -> None:
    with engine.connect() as conn:
        must_change = conn.execute(
            text(
                "SELECT is_nullable, column_default FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'users' "
                "AND column_name = 'must_change_password'"
            )
        ).one()
        assert must_change[0] == "NO"
        role_nullable = conn.execute(
            text(
                "SELECT is_nullable FROM information_schema.columns "
                "WHERE table_schema = 'ehospital' AND table_name = 'roles' "
                "AND column_name = 'hospital_id'"
            )
        ).scalar_one()
        assert role_nullable == "NO"
        tables = set(
            conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'ehospital'"
                )
            ).scalars()
        )
        assert {"sessions", "login_history", "user_departments"} <= tables
        permission_count = conn.execute(
            text("SELECT count(*) FROM ehospital.permissions")
        ).scalar_one()
        assert permission_count >= 28


def test_lockout_and_audit_persist_only_when_committed(engine: Engine) -> None:
    hospital_id, branch_id = _tenant(engine)
    user = _user(hospital_id, branch_id, f"lock.{uuid4().hex[:6]}", f"lock.{uuid4().hex[:6]}@h.pk")
    with Session(engine) as seed:
        PgUserRepository(seed).add(user)
        seed.commit()

    # C1: routes commit before raising; without the commit, lockout would vanish.
    with Session(engine) as session:
        service = _auth_service(session)
        for _ in range(5):
            with pytest.raises(AuthenticationError):
                service.login(LoginCommand(user.username.value, "WrongPass1"))
        session.commit()

    with Session(engine) as verify:
        stored = PgUserRepository(verify).get(user.id)
        assert stored is not None
        assert stored.status == UserStatus.LOCKED
        assert stored.failed_login_attempts.value == 5
        failures = verify.execute(
            text(
                "SELECT count(*) FROM ehospital.login_history "
                "WHERE user_id = :uid AND failure_reason = 'invalid_password'"
            ),
            {"uid": user.id},
        ).scalar_one()
        assert failures == 5
        lock_rows = verify.execute(
            text(
                "SELECT count(*) FROM ehospital.audit_logs "
                "WHERE action = 'user:lock' AND entity_id = :uid"
            ),
            {"uid": user.id},
        ).scalar_one()
        assert lock_rows == 1

    # Without a commit the failure counter must not persist.
    rolled_back = _user(
        hospital_id, branch_id, f"rollback.{uuid4().hex[:6]}", f"rollback.{uuid4().hex[:6]}@h.pk"
    )
    with Session(engine) as seed:
        PgUserRepository(seed).add(rolled_back)
        seed.commit()
    with Session(engine) as session:
        service = _auth_service(session)
        for _ in range(3):
            with pytest.raises(AuthenticationError):
                service.login(LoginCommand(rolled_back.username.value, "WrongPass1"))
        session.rollback()
    with Session(engine) as verify:
        stored = PgUserRepository(verify).get(rolled_back.id)
        assert stored is not None
        assert stored.failed_login_attempts.value == 0


def test_refresh_reuse_revocation_persists_after_commit(engine: Engine) -> None:
    hospital_id, branch_id = _tenant(engine)
    suffix = uuid4().hex[:6]
    user = _user(hospital_id, branch_id, f"refresh.{suffix}", f"refresh.{suffix}@h.pk")
    with Session(engine) as seed:
        PgUserRepository(seed).add(user)
        seed.commit()

    with Session(engine) as session:
        pair = _auth_service(session).login(LoginCommand(user.username.value, PASSWORD))
        session.commit()
    with Session(engine) as session:
        rotated = _auth_service(session).refresh_token(
            RefreshTokenCommand(refresh_token=pair.refresh_token)
        )
        session.commit()
        assert rotated.refresh_token != pair.refresh_token

    with Session(engine) as session:
        with pytest.raises(AuthenticationError):
            _auth_service(session).refresh_token(
                RefreshTokenCommand(refresh_token=pair.refresh_token)
            )
        session.commit()  # route persists the reuse revocation before raising

    with Session(engine) as verify:
        row = verify.execute(
            text(
                "SELECT revoked_at, revoked_reason FROM ehospital.sessions WHERE session_id = :sid"
            ),
            {"sid": pair.session_id},
        ).one()
        assert row[0] is not None
        assert row[1] == "token_reuse"
        reuse_audit = verify.execute(
            text("SELECT count(*) FROM ehospital.audit_logs WHERE action = 'session:token_reuse'")
        ).scalar_one()
        assert reuse_audit >= 1


def test_tenant_scoping_and_per_hospital_roles(engine: Engine) -> None:
    hospital_a, branch_a = _tenant(engine)
    hospital_b, branch_b = _tenant(engine)
    with Session(engine) as session:
        role_a = Role.create(RoleName("doctor"), "Doctor A", hospital_a)
        role_b = Role.create(RoleName("doctor"), "Doctor B", hospital_b)
        PgRoleRepository(session).add(role_a)
        PgRoleRepository(session).add(role_b)
        user_a = _user(hospital_a, branch_a, f"doc.{uuid4().hex[:6]}", f"a.{uuid4().hex[:6]}@h.pk")
        user_b = _user(hospital_b, branch_b, f"doc.{uuid4().hex[:6]}", f"b.{uuid4().hex[:6]}@h.pk")
        PgUserRepository(session).add(user_a)
        PgUserRepository(session).add(user_b)
        session.commit()

    with Session(engine) as session:
        users_a = PgUserRepository(session).list_by_hospital(hospital_a)
        assert all(u.hospital_id == hospital_a for u in users_a)
        assert user_b.id not in {u.id for u in users_a}
        roles = PgRoleRepository(session)
        assert roles.get_by_name(RoleName("doctor"), hospital_a).id == role_a.id
        assert roles.get_by_name(RoleName("doctor"), hospital_b).id == role_b.id
        # Cross-tenant assignment is refused by the repository.
        with pytest.raises(ValueError):
            PgUserRoleRepository(session).assign(user_a.id, role_b.id)


def test_user_department_names_are_tenant_scoped(engine: Engine) -> None:
    hospital_id, branch_id = _tenant(engine)
    other_hospital_id, other_branch_id = _tenant(engine)
    user_id = uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO ehospital.users (user_id, hospital_id, branch_id, username, email, "
                "full_name, password_hash, status) "
                "VALUES (:id, :hospital_id, :branch_id, :username, :email, :name, :hash, 'ACTIVE')"
            ),
            {
                "id": user_id,
                "hospital_id": hospital_id,
                "branch_id": branch_id,
                "username": f"dept.user.{user_id.hex[:8]}",
                "email": f"dept.{user_id.hex[:8]}@example.pk",
                "name": "Synthetic Department User",
                "hash": PasswordHash.from_plain(PASSWORD).value,
            },
        )
        dept_id = conn.execute(
            text(
                "INSERT INTO ehospital.departments "
                "(department_id, hospital_id, branch_id, code, name, status) "
                "VALUES (:id, :hospital_id, :branch_id, 'MED', 'Medicine', 'ACTIVE') "
                "RETURNING department_id"
            ),
            {"id": uuid4(), "hospital_id": hospital_id, "branch_id": branch_id},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO ehospital.user_departments "
                "(hospital_id, user_id, department_id, is_primary) "
                "VALUES (:hospital_id, :user_id, :department_id, true)"
            ),
            {"hospital_id": hospital_id, "user_id": user_id, "department_id": dept_id},
        )
        # A different tenant's department with the same code must not leak.
        conn.execute(
            text(
                "INSERT INTO ehospital.departments "
                "(department_id, hospital_id, branch_id, code, name, status) "
                "VALUES (:id, :hospital_id, :branch_id, 'MED', 'Other Tenant', 'ACTIVE')"
            ),
            {"id": uuid4(), "hospital_id": other_hospital_id, "branch_id": other_branch_id},
        )

    from ehospital.modules.identity.infrastructure.department_repository import (
        PgDepartmentRepository,
    )

    with Session(engine) as session:
        repo = PgDepartmentRepository(session)
        assert list(repo.list_user_departments(hospital_id, user_id)) == ["Medicine"]
        assert list(repo.list_user_departments(other_hospital_id, user_id)) == []


def test_unknown_permission_codes_do_not_replace_existing_mapping(engine: Engine) -> None:
    hospital_id, _ = _tenant(engine)
    with Session(engine) as session:
        suffix = "".join(c for c in uuid4().hex if c.isalpha())[:6]
        role = Role.create(RoleName(f"clerk_{suffix}"), "Clerk", hospital_id)
        PgRoleRepository(session).add(role)
        repo = PgPermissionRepository(session)
        repo.set_role_permissions(role.id, {Permission("billing:read")})
        session.commit()

    with Session(engine) as session:
        repo = PgPermissionRepository(session)
        with pytest.raises(ValueError, match="Unknown permission"):
            repo.set_role_permissions(role.id, {Permission("ghost:read")})
        session.rollback()
    with Session(engine) as verify:
        codes = {p.value for p in PgPermissionRepository(verify).get_role_permissions(role.id)}
        assert codes == {"billing:read"}


def test_duplicate_username_checked_inside_hospital(engine: Engine) -> None:
    hospital_a, branch_a = _tenant(engine)
    hospital_b, branch_b = _tenant(engine)
    username = f"shared.{uuid4().hex[:6]}"
    with Session(engine) as session:
        repo = PgUserRepository(session)
        repo.add(_user(hospital_a, branch_a, username, f"a.{uuid4().hex[:6]}@h.pk"))
        repo.add(_user(hospital_b, branch_b, username, f"b.{uuid4().hex[:6]}@h.pk"))
        session.commit()
    with Session(engine) as session:
        repo = PgUserRepository(session)
        found_a = repo.get_by_username(Username(username), hospital_a)
        found_b = repo.get_by_username(Username(username), hospital_b)
        assert found_a is not None and found_a.hospital_id == hospital_a
        assert found_b is not None and found_b.hospital_id == hospital_b
        assert found_a.id != found_b.id


def test_role_code_format_constraint_rejects_invalid_reference_data(engine: Engine) -> None:
    hospital_id, _ = _tenant(engine)
    with engine.connect() as conn:
        constraint_exists = conn.execute(
            text(
                "SELECT 1 FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "JOIN pg_namespace n ON n.oid = t.relnamespace "
                "WHERE n.nspname = 'ehospital' AND t.relname = 'roles' "
                "AND c.conname = 'ck_roles_code_format'"
            )
        ).scalar_one_or_none()
    assert constraint_exists == 1
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO ehospital.roles (hospital_id, code, name) "
                    "VALUES (:hospital_id, :code, :name)"
                ),
                {"hospital_id": hospital_id, "code": "bad-role-1", "name": "Bad Role"},
            )
