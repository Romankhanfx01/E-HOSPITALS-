"""Organization PostgreSQL integration tests (require a migrated real database).

Proves the guarantees in-memory doubles cannot: SQL row round-trips, versioned
settings history, the single open tariff constraint, in-use foreign keys, and
CNIC encryption-at-rest with a keyed search hash.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ehospital.config import get_settings
from ehospital.modules.organization.application.errors import ConflictError
from ehospital.modules.organization.domain.branch import Branch
from ehospital.modules.organization.domain.department import Department
from ehospital.modules.organization.domain.hospital import HospitalSettings
from ehospital.modules.organization.domain.service import Service, ServicePrice
from ehospital.modules.organization.domain.staff import Doctor, Staff
from ehospital.modules.organization.infrastructure.branch_repository import PgBranchRepository
from ehospital.modules.organization.infrastructure.catalog_repository import (
    PgServicePriceRepository,
    PgServiceRepository,
)
from ehospital.modules.organization.infrastructure.department_repository import (
    PgDepartmentRepository,
)
from ehospital.modules.organization.infrastructure.doctor_repository import PgDoctorRepository
from ehospital.modules.organization.infrastructure.hospital_repository import (
    PgHospitalRepository,
)
from ehospital.modules.organization.infrastructure.staff_repository import PgStaffRepository

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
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
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        hospital = conn.execute(
            text(
                "INSERT INTO ehospital.hospitals (code, name) "
                "VALUES (:code, :name) RETURNING hospital_id"
            ),
            {"code": f"OH-{suffix}", "name": f"Org Hospital {suffix}"},
        ).scalar_one()
        branch = conn.execute(
            text(
                "INSERT INTO ehospital.branches (hospital_id, code, name) "
                "VALUES (:hospital_id, :code, :name) RETURNING branch_id"
            ),
            {"hospital_id": hospital, "code": f"B-{suffix}", "name": f"Branch {suffix}"},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO ehospital.users (hospital_id, username, password_hash, status) "
                "VALUES (:hospital_id, :username, 'synthetic', 'ACTIVE')"
            ),
            {"hospital_id": hospital, "username": f"org_actor_{suffix}"},
        )
    return UUID(str(hospital)), UUID(str(branch))


def _actor(engine: Engine, hospital_id: UUID) -> UUID:
    with engine.connect() as conn:
        return UUID(
            str(
                conn.execute(
                    text(
                        "SELECT user_id FROM ehospital.users WHERE hospital_id = :hospital_id "
                        "ORDER BY created_at DESC LIMIT 1"
                    ),
                    {"hospital_id": hospital_id},
                ).scalar_one()
            )
        )


def test_migration_0004_schema_contract(engine: Engine) -> None:
    with engine.connect() as conn:
        tables = set(
            conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'ehospital'"
                )
            ).scalars()
        )
        assert {"hospital_settings_history", "doctor_leaves"} <= tables
        columns = set(
            conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'ehospital' AND table_name = 'service_prices'"
                )
            ).scalars()
        )
        assert {"change_reason", "created_by", "created_at"} <= columns
        index = conn.execute(
            text("SELECT indexname FROM pg_indexes WHERE schemaname = 'ehospital'")
        ).scalars()
        assert "ux_service_prices_current" in set(index)


def test_hospital_profile_and_versioned_settings(engine: Engine) -> None:
    hospital_id, _ = _tenant(engine)
    actor_id = _actor(engine, hospital_id)
    with Session(engine) as session:
        repo = PgHospitalRepository(session)
        hospital = repo.get(hospital_id)
        assert hospital is not None
        assert hospital.settings_version == 1
        assert hospital.settings.token_prefix == "T"
        hospital.apply_profile(
            name="Org Hospital Renamed",
            legal_name="Org Hospital (Pvt)",
            timezone="Asia/Karachi",
            currency_code="PKR",
            address="1 Road",
            phone="021-111",
            email="org@example.pk",
            website="https://org.example.pk",
            logo_url=None,
            registration_no="REG-1",
            licence_no="LIC-1",
        )
        repo.save_profile(hospital)
        session.commit()

    with Session(engine) as session:
        repo = PgHospitalRepository(session)
        hospital = repo.get(hospital_id)
        assert hospital is not None
        assert hospital.name == "Org Hospital Renamed"
        assert hospital.email == "org@example.pk"
        hospital.apply_settings(
            HospitalSettings(token_prefix="O", notification_channels=("INAPP", "SMS"))
        )
        repo.save_settings(
            hospital,
            changed_by=actor_id,
            reason="Initial configuration",
            expected_version=1,
        )
        session.commit()

    with Session(engine) as session:
        repo = PgHospitalRepository(session)
        hospital = repo.get(hospital_id)
        assert hospital is not None
        assert hospital.settings_version == 2
        assert hospital.settings.token_prefix == "O"
        history = repo.list_settings_history(hospital_id)
        assert len(history) == 1
        assert history[0]["version"] == 2
        assert history[0]["reason"] == "Initial configuration"
        # Stale optimistic lock is rejected and leaves the stored row intact.
        hospital.apply_settings(HospitalSettings(token_prefix="Z"))
        with pytest.raises(ConflictError, match="modified concurrently"):
            repo.save_settings(hospital, changed_by=actor_id, reason="stale", expected_version=1)
        session.rollback()
        refreshed = repo.get(hospital_id)
        assert refreshed is not None
        assert refreshed.settings_version == 2
        assert refreshed.settings.token_prefix == "O"


def test_effective_dated_price_rows_and_single_open_tariff(engine: Engine) -> None:
    hospital_id, branch_id = _tenant(engine)
    actor_id = _actor(engine, hospital_id)
    with Session(engine) as session:
        services = PgServiceRepository(session)
        prices = PgServicePriceRepository(session)
        service = Service.create(
            hospital_id=hospital_id,
            code="CONS",
            name="Consultation",
            category="CONSULTATION",
        )
        services.add(service)
        session.flush()
        first = ServicePrice.create(
            service_id=service.id,
            branch_id=branch_id,
            payer_code="SELF",
            amount=Decimal("1500.00"),
            effective_from=date(2026, 1, 1),
            reason="Initial tariff",
            created_by=actor_id,
        )
        prices.add_replacing_current(first, current_price_id=None)
        session.flush()
        second = ServicePrice.create(
            service_id=service.id,
            branch_id=branch_id,
            payer_code="SELF",
            amount=Decimal("1800.00"),
            effective_from=date(2026, 7, 1),
            reason="Annual revision",
            created_by=actor_id,
        )
        current = prices.get_current(service.id, branch_id, "SELF")
        assert current is not None and current.id == first.id
        prices.add_replacing_current(second, current_price_id=current.id)
        session.flush()

        history = prices.list_history(service.id)
        assert [p.amount for p in history] == [Decimal("1800.00"), Decimal("1500.00")]
        assert history[1].effective_to == date(2026, 7, 1)
        resolved_june = prices.resolve(service.id, branch_id, "SELF", date(2026, 6, 30))
        resolved_july = prices.resolve(service.id, branch_id, "SELF", date(2026, 7, 1))
        assert resolved_june is not None and resolved_june.amount == Decimal("1500.00")
        assert resolved_july is not None and resolved_july.amount == Decimal("1800.00")
        assert services.is_in_use(service.id)

        # Database guard: a second open-ended tariff for the same key is rejected.
        session.rollback()
        duplicate = ServicePrice.create(
            service_id=service.id,
            branch_id=branch_id,
            payer_code="SELF",
            amount=Decimal("1900.00"),
            effective_from=date(2026, 8, 1),
            reason="Duplicate",
            created_by=None,
        )
        with pytest.raises(IntegrityError):
            prices.add_replacing_current(duplicate, current_price_id=None)
        session.rollback()


def test_in_use_department_is_protected_by_foreign_key(engine: Engine) -> None:
    hospital_id, branch_id = _tenant(engine)
    with Session(engine) as session:
        departments = PgDepartmentRepository(session)
        staff = PgStaffRepository(session)
        department = Department.create(
            hospital_id=hospital_id,
            branch_id=branch_id,
            code="MED",
            name="Medicine",
            opd_days=("MON",),
            operating_hours={"MON": "09:00-13:00"},
        )
        departments.add(department)
        session.flush()
        assert departments.is_in_use(department.id) is False
        member = Staff.create(
            hospital_id=hospital_id,
            branch_id=branch_id,
            employee_no="EMP-001",
            full_name="Dr In Use",
            department_id=department.id,
        )
        staff.add(member)
        session.flush()
        assert departments.is_in_use(department.id) is True
        with pytest.raises(IntegrityError):
            departments.delete(department.id)
        session.rollback()


def test_staff_cnic_is_encrypted_and_searchable_by_keyed_hash(engine: Engine) -> None:
    hospital_id, branch_id = _tenant(engine)
    other_hospital_id, _ = _tenant(engine)
    cnic = "35202-1234567-9"
    with Session(engine) as session:
        repo = PgStaffRepository(session)
        staff = Staff.create(
            hospital_id=hospital_id,
            branch_id=branch_id,
            employee_no="EMP-CNIC",
            full_name="Dr Encrypted",
            cnic=cnic,
        )
        repo.add(staff, cnic=cnic)
        session.flush()
        raw = session.execute(
            text(
                "SELECT cnic_encrypted, cnic_search_hash, cnic_last4, "
                "pgp_sym_decrypt(cnic_encrypted, :key) AS plain "
                "FROM ehospital.staff WHERE staff_id = :id"
            ),
            {"id": staff.id, "key": get_settings().secret_key},
        ).one()
        assert raw[0] is not None
        assert b"3520212345679" not in bytes(raw[0])
        assert raw[2] == "5679"
        assert raw[3] == cnic
        found = repo.find_by_cnic(hospital_id, "3520212345679")
        assert found is not None and found.id == staff.id
        assert repo.find_by_cnic(hospital_id, "3520212345679", exclude_staff_id=staff.id) is None
        assert repo.find_by_cnic(other_hospital_id, "3520212345679") is None
        # Other-tenant listing never returns this staff member.
        assert repo.list_by_hospital(other_hospital_id) == []
        assert [s.id for s in repo.list_by_hospital(hospital_id, branch_id=branch_id)] == [staff.id]


def test_branch_department_staff_doctor_roundtrip_and_isolation(engine: Engine) -> None:
    hospital_id, branch_id = _tenant(engine)
    other_hospital_id, other_branch_id = _tenant(engine)
    with Session(engine) as session:
        branches = PgBranchRepository(session)
        departments = PgDepartmentRepository(session)
        staff_repo = PgStaffRepository(session)
        doctors = PgDoctorRepository(session)

        branch = Branch.create(hospital_id=hospital_id, code="NORTH", name="North Campus")
        branches.add(branch)
        session.flush()
        dept = Department.create(
            hospital_id=hospital_id,
            branch_id=branch.id,
            code="CARD",
            name="Cardiology",
            department_type="CLINICAL",
            opd_days=("MON", "WED"),
            operating_hours={"MON": "09:00-13:00"},
        )
        departments.add(dept)
        session.flush()
        loaded_dept = departments.get(dept.id)
        assert loaded_dept is not None
        assert loaded_dept.opd_days == ("MON", "WED")
        assert loaded_dept.operating_hours == {"MON": "09:00-13:00"}
        assert departments.get_by_code(branch.id, "CARD") is not None

        member = Staff.create(
            hospital_id=hospital_id,
            branch_id=branch.id,
            employee_no="EMP-200",
            full_name="Dr Roundtrip",
            department_id=dept.id,
            designation="Consultant",
            joining_date=date(2026, 1, 5),
        )
        staff_repo.add(member)
        session.flush()
        doctor = Doctor.create(
            staff_id=member.id,
            hospital_id=hospital_id,
            branch_id=branch.id,
            registration_no="PMC-777",
            credential_expiry=date(2027, 1, 1),
            consultation_fee=Decimal("2500.50"),
            credential_alert_days=45,
        )
        doctors.add(doctor)
        session.flush()
        loaded = doctors.get(doctor.id)
        assert loaded is not None
        assert loaded.consultation_fee == Decimal("2500.50")
        assert loaded.credential_alert_days == 45
        loaded.update_credentials(
            registration_no="PMC-778",
            credential_expiry=date(2028, 1, 1),
            specialty="Cardiology",
            qualification="FCPS",
            consultation_fee=Decimal("3000.00"),
            credential_alert_days=60,
        )
        doctors.save(loaded)
        session.flush()
        assert [d.registration_no for d in doctors.list_by_hospital(hospital_id)] == ["PMC-778"]
        assert doctors.list_by_hospital(other_hospital_id) == []
        assert branches.list_by_hospital(other_hospital_id) != []
        assert branches.get_by_code(other_hospital_id, "NORTH") is None
        assert departments.list_by_hospital(other_hospital_id) == []
        assert staff_repo.get_by_employee_no(other_hospital_id, "EMP-200") is None
        assert other_branch_id != branch.id
