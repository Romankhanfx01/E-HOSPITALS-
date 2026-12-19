"""Unit tests for Organization application services (ADM-001..ADM-004)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.commands import (
    AddServicePriceCommand,
    CreateBranchCommand,
    CreateDepartmentCommand,
    CreateDoctorCommand,
    CreateServiceCommand,
    CreateStaffCommand,
    UpdateBranchCommand,
    UpdateDepartmentCommand,
    UpdateDoctorCommand,
    UpdateHospitalProfileCommand,
    UpdateHospitalSettingsCommand,
    UpdateServiceCommand,
    UpdateStaffCommand,
)
from ehospital.modules.organization.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.modules.organization.application.services.catalog_service import (
    ServiceCatalogService,
)
from ehospital.modules.organization.application.services.hospital_admin_service import (
    HospitalAdminService,
)
from ehospital.modules.organization.application.services.workforce_service import (
    WorkforceService,
)
from ehospital.modules.organization.domain.hospital import HospitalSettings
from org_fakes import (
    BRANCH,
    HOSPITAL,
    OTHER_BRANCH,
    OTHER_HOSPITAL,
    USER,
    MemoryAuditWriter,
    MemoryBranchRepository,
    MemoryDepartmentRepository,
    MemoryDoctorRepository,
    MemoryHospitalRepository,
    MemoryServicePriceRepository,
    MemoryServiceRepository,
    MemoryStaffRepository,
    MemoryUserDirectory,
    make_actor,
    make_branch,
    make_hospital,
)


class World:
    def __init__(self) -> None:
        self.audit = MemoryAuditWriter()
        self.hospitals = MemoryHospitalRepository()
        self.branches = MemoryBranchRepository()
        self.departments = MemoryDepartmentRepository()
        self.staff = MemoryStaffRepository()
        self.doctors = MemoryDoctorRepository()
        self.services = MemoryServiceRepository()
        self.prices = MemoryServicePriceRepository()
        self.users = MemoryUserDirectory()
        self.hospitals.hospitals[HOSPITAL] = make_hospital()
        self.branches.branches[BRANCH] = make_branch()
        self.hospitals.hospitals[OTHER_HOSPITAL] = make_hospital(OTHER_HOSPITAL)
        self.branches.branches[OTHER_BRANCH] = make_branch(OTHER_BRANCH, OTHER_HOSPITAL)
        self.admin = HospitalAdminService(
            hospital_repo=self.hospitals,
            branch_repo=self.branches,
            department_repo=self.departments,
            user_directory=self.users,
            audit_writer=self.audit,
        )
        self.workforce = WorkforceService(
            staff_repo=self.staff,
            doctor_repo=self.doctors,
            branch_repo=self.branches,
            department_repo=self.departments,
            audit_writer=self.audit,
        )
        self.catalog = ServiceCatalogService(
            service_repo=self.services,
            price_repo=self.prices,
            branch_repo=self.branches,
            department_repo=self.departments,
            audit_writer=self.audit,
        )
        self.actor = make_actor()
        self.reader = make_actor(permissions=frozenset({"organization:read"}))
        self.nobody = make_actor(permissions=frozenset())

    def department(self, actor: ActingUser | None = None) -> object:
        return self.admin.create_department(
            CreateDepartmentCommand(branch_id=BRANCH, code="MED", name="Medicine"),
            actor or self.actor,
        )

    def staff_member(self, employee_no: str = "EMP-001", cnic: str | None = None) -> object:
        return self.workforce.create_staff(
            CreateStaffCommand(
                branch_id=BRANCH,
                employee_no=employee_no,
                full_name="Dr Ayesha Khan",
                cnic=cnic,
            ),
            self.actor,
        )

    def service(self, code: str = "CONS") -> object:
        return self.catalog.create_service(
            CreateServiceCommand(code=code, name="Consultation", category="CONSULTATION"),
            self.actor,
        )

    def add_price(
        self, service_id: object, amount: str = "1500.00", effective_from: date = date(2026, 1, 1)
    ) -> object:
        return self.catalog.add_price(
            AddServicePriceCommand(
                service_id=service_id,  # type: ignore[arg-type]
                branch_id=BRANCH,
                payer_code="SELF",
                amount=Decimal(amount),
                effective_from=effective_from,
                reason="Tariff update",
            ),
            self.actor,
        )


@pytest.fixture
def world() -> World:
    return World()


# ------------------------------------------------------------------ hospital admin


def test_permission_required_for_every_operation(world: World) -> None:
    with pytest.raises(AuthorizationError, match="organization:read"):
        world.admin.get_hospital(world.nobody)
    with pytest.raises(AuthorizationError, match="organization:manage"):
        world.admin.update_profile(UpdateHospitalProfileCommand(name="X"), world.reader)
    with pytest.raises(AuthorizationError, match="organization:manage"):
        world.admin.create_branch(CreateBranchCommand(code="B1", name="Branch"), world.reader)
    with pytest.raises(AuthorizationError, match="organization:read"):
        world.workforce.list_staff(world.nobody)
    with pytest.raises(AuthorizationError, match="organization:manage"):
        world.catalog.create_service(
            CreateServiceCommand(code="S1", name="S", category="LAB"), world.reader
        )
    assert world.audit.events == []


def test_reader_can_read_but_not_write(world: World) -> None:
    assert world.admin.get_hospital(world.reader).id == HOSPITAL
    assert world.admin.list_branches(world.reader)[0].id == BRANCH
    assert world.workforce.list_doctors(world.reader) == []
    assert world.catalog.list_services(world.reader) == []


def test_missing_hospital_is_not_found(world: World) -> None:
    ghost = make_actor(hospital_id=uuid4())
    with pytest.raises(NotFoundError, match="Hospital not found"):
        world.admin.get_hospital(ghost)


def test_update_profile_audits_before_and_after(world: World) -> None:
    hospital = world.admin.update_profile(
        UpdateHospitalProfileCommand(
            name="New Name",
            legal_name="New Legal",
            timezone="Asia/Karachi",
            currency_code="PKR",
            address="1 Road",
            phone="021-0000000",
            email="info@example.pk",
            website="https://example.pk",
            logo_url=None,
            registration_no="REG-9",
            licence_no="LIC-9",
        ),
        world.actor,
    )
    assert hospital.name == "New Name"
    assert world.hospitals.hospitals[HOSPITAL].email == "info@example.pk"
    event = world.audit.events[-1]
    assert event.action == "hospital:profile_update"
    assert event.before is not None and event.before["name"] == "Synthetic General Hospital"
    assert event.after is not None and event.after["name"] == "New Name"
    assert event.hospital_id == HOSPITAL
    assert str(event.actor) == str(USER)


def test_update_settings_versions_history_and_audit(world: World) -> None:
    settings = HospitalSettings(token_prefix="K", notification_channels=("INAPP", "SMS"))
    hospital = world.admin.update_settings(
        UpdateHospitalSettingsCommand(settings=settings, expected_version=1, reason="Go live"),
        world.actor,
    )
    assert hospital.settings_version == 2
    assert hospital.settings.token_prefix == "K"
    history = world.admin.list_settings_history(world.actor)
    assert len(history) == 1
    assert history[0]["version"] == 2
    assert history[0]["reason"] == "Go live"
    event = world.audit.events[-1]
    assert event.action == "hospital:settings_update"
    assert event.before is not None and event.before["token_prefix"] == "T"
    assert event.after is not None and event.after["token_prefix"] == "K"
    assert event.reason == "Go live"


def test_update_settings_rejects_stale_expected_version(world: World) -> None:
    with pytest.raises(ConflictError, match="modified by another user"):
        world.admin.update_settings(
            UpdateHospitalSettingsCommand(
                settings=HospitalSettings(token_prefix="K"), expected_version=99
            ),
            world.actor,
        )
    assert world.hospitals.hospitals[HOSPITAL].settings_version == 1


def test_update_settings_concurrent_conflict(world: World) -> None:
    world.hospitals.fail_next_save = True
    with pytest.raises(ConflictError, match="modified concurrently"):
        world.admin.update_settings(
            UpdateHospitalSettingsCommand(settings=HospitalSettings(token_prefix="K")),
            world.actor,
        )


def test_branch_lifecycle_and_duplicate_code(world: World) -> None:
    branch = world.admin.create_branch(
        CreateBranchCommand(code="city", name="City Campus", address="Road", phone="123"),
        world.actor,
    )
    assert branch.code == "CITY"
    assert world.audit.events[-1].action == "branch:create"
    with pytest.raises(ConflictError, match="already exists"):
        world.admin.create_branch(CreateBranchCommand(code="CITY", name="Dup"), world.actor)
    updated = world.admin.update_branch(
        UpdateBranchCommand(branch_id=branch.id, name="City Campus 2", address=None, phone=None),
        world.actor,
    )
    assert updated.name == "City Campus 2"
    assert world.audit.events[-1].action == "branch:update"
    deactivated = world.admin.deactivate_branch(branch.id, world.actor)
    assert deactivated.status.value == "INACTIVE"
    # Idempotent deactivate does not append a second audit row.
    count = len(world.audit.events)
    world.admin.deactivate_branch(branch.id, world.actor)
    assert len(world.audit.events) == count


def test_cannot_deactivate_own_session_branch_or_touch_other_tenant(world: World) -> None:
    with pytest.raises(ConflictError, match="current session"):
        world.admin.deactivate_branch(BRANCH, world.actor)
    with pytest.raises(NotFoundError, match="Branch not found"):
        world.admin.update_branch(
            UpdateBranchCommand(branch_id=OTHER_BRANCH, name="Hijack", address=None, phone=None),
            world.actor,
        )


def test_department_create_validates_branch_head_and_duplicates(world: World) -> None:
    head = uuid4()
    world.users.users.add((head, HOSPITAL))
    dept = world.admin.create_department(
        CreateDepartmentCommand(
            branch_id=BRANCH,
            code="card",
            name="Cardiology",
            department_type="clinical",
            head_user_id=head,
            opd_days=("MON", "WED"),
            operating_hours={"MON": "09:00-13:00"},
        ),
        world.actor,
    )
    assert dept.code == "CARD"
    assert dept.head_user_id == head
    with pytest.raises(ConflictError, match="already exists"):
        world.admin.create_department(
            CreateDepartmentCommand(branch_id=BRANCH, code="CARD", name="Dup"), world.actor
        )
    with pytest.raises(ValueError, match="Head user"):
        world.admin.create_department(
            CreateDepartmentCommand(branch_id=BRANCH, code="ENT", name="ENT", head_user_id=uuid4()),
            world.actor,
        )
    foreign_branch = make_branch(uuid4(), OTHER_HOSPITAL)
    world.branches.branches[foreign_branch.id] = foreign_branch
    with pytest.raises(NotFoundError, match="Branch not found"):
        world.admin.create_department(
            CreateDepartmentCommand(branch_id=foreign_branch.id, code="ENT", name="ENT"),
            world.actor,
        )


def test_department_update_deactivate_and_list_filter(world: World) -> None:
    dept = world.department()
    assert world.admin.list_departments(world.actor, BRANCH)[0].id == dept.id  # type: ignore[attr-defined]
    assert world.admin.list_departments(world.actor, OTHER_BRANCH) == []
    updated = world.admin.update_department(
        UpdateDepartmentCommand(
            department_id=dept.id,  # type: ignore[attr-defined]
            name="Internal Medicine",
            department_type=None,
            head_user_id=None,
            opd_days=("TUE",),
            operating_hours={},
        ),
        world.actor,
    )
    assert updated.name == "Internal Medicine"
    assert world.audit.events[-1].action == "department:update"
    assert world.audit.events[-1].before is not None
    world.admin.deactivate_department(dept.id, world.actor)  # type: ignore[attr-defined]
    assert world.audit.events[-1].action == "department:deactivate"
    with pytest.raises(NotFoundError, match="Department not found"):
        world.admin.deactivate_department(uuid4(), world.actor)


def test_department_in_use_is_deactivated_not_deleted(world: World) -> None:
    dept = world.department()
    dept_id = dept.id  # type: ignore[attr-defined]
    world.departments.in_use.add(dept_id)
    with pytest.raises(ConflictError, match="deactivate it instead"):
        world.admin.delete_department(dept_id, world.actor)
    assert world.departments.get(dept_id) is not None
    world.admin.deactivate_department(dept_id, world.actor)
    assert world.departments.get(dept_id).is_active is False  # type: ignore[union-attr]


def test_unused_department_can_be_deleted_with_audit(world: World) -> None:
    dept = world.department()
    dept_id = dept.id  # type: ignore[attr-defined]
    world.admin.delete_department(dept_id, world.actor)
    assert world.departments.get(dept_id) is None
    assert world.audit.events[-1].action == "department:delete"
    assert world.audit.events[-1].before is not None


# ------------------------------------------------------------------ workforce


def test_staff_create_dedupes_employee_no_and_cnic(world: World) -> None:
    staff = world.staff_member("EMP-001", "35202-1234567-1")
    assert staff.cnic_last4 == "5671"  # type: ignore[attr-defined]
    with pytest.raises(ConflictError, match="Employee number"):
        world.staff_member("EMP-001")
    with pytest.raises(ConflictError, match="CNIC"):
        world.staff_member("EMP-002", "35202-1234567-1")
    # Same CNIC is allowed in another hospital.
    other = make_actor(hospital_id=OTHER_HOSPITAL, branch_id=OTHER_BRANCH)
    other_staff = world.workforce.create_staff(
        CreateStaffCommand(
            branch_id=OTHER_BRANCH,
            employee_no="EMP-001",
            full_name="Other Hospital Staff",
            cnic="3520212345671",
        ),
        other,
    )
    assert other_staff.hospital_id == OTHER_HOSPITAL  # type: ignore[attr-defined]


def test_staff_create_validates_branch_and_department(world: World) -> None:
    with pytest.raises(NotFoundError, match="Branch not found"):
        world.workforce.create_staff(
            CreateStaffCommand(branch_id=OTHER_BRANCH, employee_no="E1", full_name="X"),
            world.actor,
        )
    dept = world.department()
    foreign = world.admin.create_branch(
        CreateBranchCommand(code="OTHER", name="Branch 2"), world.actor
    )
    assert foreign.hospital_id == HOSPITAL
    with pytest.raises(NotFoundError, match="Department not found"):
        world.workforce.create_staff(
            CreateStaffCommand(
                branch_id=BRANCH,
                employee_no="E2",
                full_name="X",
                department_id=uuid4(),
            ),
            world.actor,
        )
    assert dept.id is not None  # type: ignore[attr-defined]


def test_staff_update_deactivate_and_self_guard(world: World) -> None:
    staff = world.staff_member()
    staff_id = staff.id  # type: ignore[attr-defined]
    updated = world.workforce.update_staff(
        UpdateStaffCommand(
            staff_id=staff_id,
            full_name="Dr Ayesha Khan",
            department_id=None,
            phone="0300-1111111",
            email="ayesha@example.pk",
            designation="Consultant",
        ),
        world.actor,
    )
    assert updated.phone == "0300-1111111"
    assert world.audit.events[-1].action == "staff:update"
    with pytest.raises(NotFoundError, match="Staff member not found"):
        world.workforce.update_staff(
            UpdateStaffCommand(staff_id=uuid4(), full_name="X"), world.actor
        )
    world.workforce.deactivate_staff(staff_id, world.actor)
    assert world.audit.events[-1].action == "staff:deactivate"
    assert world.staff.get(staff_id).status.value == "INACTIVE"  # type: ignore[union-attr]
    # A staff record linked to the acting user cannot deactivate itself.
    own = world.staff_member("EMP-OWN")
    own.user_id = USER  # type: ignore[attr-defined]
    with pytest.raises(ConflictError, match="own staff record"):
        world.workforce.deactivate_staff(own.id, world.actor)  # type: ignore[attr-defined]


def test_doctor_create_update_alerts_and_cross_tenant(world: World) -> None:
    today = datetime.now(UTC).date()
    staff = world.staff_member()
    staff_id = staff.id  # type: ignore[attr-defined]
    doctor = world.workforce.create_doctor(
        CreateDoctorCommand(
            staff_id=staff_id,
            registration_no="pmc-100",
            credential_expiry=today + timedelta(days=20),
            specialty="Medicine",
            qualification="MBBS",
            consultation_fee=Decimal("2000.00"),
            credential_alert_days=30,
        ),
        world.actor,
    )
    assert doctor.registration_no == "PMC-100"
    assert world.workforce.list_doctors(world.actor)[0].id == doctor.id  # type: ignore[attr-defined]
    with pytest.raises(ConflictError, match="already registered as a doctor"):
        world.workforce.create_doctor(
            CreateDoctorCommand(
                staff_id=staff_id, registration_no="PMC-101", credential_expiry=today
            ),
            world.actor,
        )
    with pytest.raises(NotFoundError, match="Staff member not found"):
        world.workforce.create_doctor(
            CreateDoctorCommand(staff_id=uuid4(), registration_no="PMC-X", credential_expiry=today),
            world.actor,
        )

    updated = world.workforce.update_doctor(
        UpdateDoctorCommand(
            doctor_id=doctor.id,  # type: ignore[attr-defined]
            registration_no="PMC-200",
            credential_expiry=today + timedelta(days=90),
            specialty="Cardiology",
            qualification="FCPS",
            consultation_fee=Decimal("3000.00"),
            credential_alert_days=None,
        ),
        world.actor,
    )
    assert updated.registration_no == "PMC-200"
    assert updated.credential_alert_days == 30
    assert world.audit.events[-1].action == "doctor:update"

    alerts = world.workforce.credential_alerts(world.actor, today)
    assert alerts == []
    # Within the alert window (30 days) the doctor is reported as EXPIRING.
    later = today + timedelta(days=60)
    alerts = world.workforce.credential_alerts(world.actor, later)
    assert len(alerts) == 1
    assert alerts[0]["status"] == "EXPIRING"
    assert alerts[0]["days_remaining"] == 30
    # After the expiry date the status is EXPIRED.
    expired = world.workforce.credential_alerts(world.actor, today + timedelta(days=91))
    assert expired[0]["status"] == "EXPIRED"

    # Inactive doctors and other hospitals do not appear in alerts.
    world.workforce.deactivate_doctor(doctor.id, world.actor)  # type: ignore[attr-defined]
    assert world.workforce.credential_alerts(world.actor, today + timedelta(days=91)) == []
    other = make_actor(hospital_id=OTHER_HOSPITAL, branch_id=OTHER_BRANCH)
    assert world.workforce.list_doctors(other) == []
    with pytest.raises(NotFoundError, match="Doctor not found"):
        world.workforce.update_doctor(
            UpdateDoctorCommand(
                doctor_id=doctor.id, registration_no="HACK", credential_expiry=today
            ),  # type: ignore[attr-defined]
            other,
        )


# ------------------------------------------------------------------ service catalog & prices


def test_service_catalog_lifecycle_and_in_use_delete(world: World) -> None:
    service = world.service()
    service_id = service.id  # type: ignore[attr-defined]
    with pytest.raises(ConflictError, match="already exists"):
        world.service()
    updated = world.catalog.update_service(
        UpdateServiceCommand(
            service_id=service_id,
            name="Specialist Consultation",
            category="CONSULTATION",
            department_id=None,
            description="Specialist OPD",
            tax_applicable=True,
        ),
        world.actor,
    )
    assert updated.name == "Specialist Consultation"
    assert world.audit.events[-1].action == "service:update"
    assert (
        list(world.catalog.list_services(world.actor, category="CONSULTATION"))[0].id == service_id
    )
    assert world.catalog.list_services(world.actor, status="INACTIVE") == []
    world.catalog.deactivate_service(service_id, world.actor)
    assert world.audit.events[-1].action == "service:deactivate"
    assert world.catalog.list_services(world.actor, status="INACTIVE")[0].id == service_id
    count = len(world.audit.events)
    world.catalog.deactivate_service(service_id, world.actor)
    assert len(world.audit.events) == count


def test_service_delete_unused_and_cross_tenant(world: World) -> None:
    service = world.service("LAB-01")
    service_id = service.id  # type: ignore[attr-defined]
    world.catalog.delete_service(service_id, world.actor)
    assert world.services.get(service_id) is None
    assert world.audit.events[-1].action == "service:delete"
    with pytest.raises(NotFoundError, match="Service not found"):
        world.catalog.delete_service(service_id, world.actor)


def test_service_in_use_cannot_be_deleted(world: World) -> None:
    service = world.service()
    service_id = service.id  # type: ignore[attr-defined]
    world.services.in_use.add(service_id)
    with pytest.raises(ConflictError, match="deactivate it instead"):
        world.catalog.delete_service(service_id, world.actor)
    assert world.services.get(service_id) is not None


def test_effective_dated_price_history(world: World) -> None:
    service = world.service()
    service_id = service.id  # type: ignore[attr-defined]
    first = world.add_price(service_id, "1500.00", date(2026, 1, 1))
    second = world.add_price(service_id, "1800.00", date(2026, 7, 1))
    history = world.catalog.list_prices(service_id, world.actor)
    assert [p.id for p in history] == [second.id, first.id]  # type: ignore[attr-defined]
    assert history[0].effective_from == date(2026, 7, 1)
    assert history[0].effective_to is None
    assert history[1].effective_to == date(2026, 7, 1)
    assert history[1].amount == Decimal("1500.00")
    assert history[0].created_by == USER
    event = world.audit.events[-1]
    assert event.action == "service_price:add"
    assert event.before is not None and event.before["amount"] == "1500.00"
    assert event.after is not None and event.after["amount"] == "1800.00"
    assert event.reason == "Tariff update"


def test_price_lookup_uses_effective_boundaries(world: World) -> None:
    service = world.service()
    service_id = service.id  # type: ignore[attr-defined]
    world.add_price(service_id, "1500.00", date(2026, 1, 1))
    world.add_price(service_id, "1800.00", date(2026, 7, 1))

    def resolve(on_date: date) -> Decimal | None:
        found = world.catalog.resolve_price(
            service_id, world.actor, branch_id=BRANCH, payer_code="self", on_date=on_date
        )
        return None if found is None else found.amount

    assert resolve(date(2025, 12, 31)) is None
    assert resolve(date(2026, 1, 1)) == Decimal("1500.00")
    assert resolve(date(2026, 6, 30)) == Decimal("1500.00")
    assert resolve(date(2026, 7, 1)) == Decimal("1800.00")
    assert resolve(date(2027, 1, 1)) == Decimal("1800.00")


def test_price_change_must_move_forward_and_is_tenant_scoped(world: World) -> None:
    service = world.service()
    service_id = service.id  # type: ignore[attr-defined]
    world.add_price(service_id, "1500.00", date(2026, 7, 1))
    with pytest.raises(ConflictError, match="after the current price"):
        world.add_price(service_id, "1600.00", date(2026, 7, 1))
    with pytest.raises(ConflictError, match="after the current price"):
        world.add_price(service_id, "1600.00", date(2026, 6, 30))
    with pytest.raises(NotFoundError, match="Branch not found"):
        world.catalog.add_price(
            AddServicePriceCommand(
                service_id=service_id,
                branch_id=OTHER_BRANCH,
                payer_code="SELF",
                amount=Decimal("10"),
                effective_from=date(2026, 8, 1),
                reason="x",
            ),
            world.actor,
        )
    other_actor = make_actor(hospital_id=OTHER_HOSPITAL, branch_id=OTHER_BRANCH)
    with pytest.raises(NotFoundError, match="Service not found"):
        world.catalog.add_price(
            AddServicePriceCommand(
                service_id=service_id,
                branch_id=BRANCH,
                payer_code="SELF",
                amount=Decimal("10"),
                effective_from=date(2026, 8, 1),
                reason="x",
            ),
            other_actor,
        )
    with pytest.raises(ValueError, match="two decimal"):
        world.catalog.add_price(
            AddServicePriceCommand(
                service_id=service_id,
                branch_id=BRANCH,
                payer_code="SELF",
                amount=Decimal("10.001"),
                effective_from=date(2026, 8, 1),
                reason="x",
            ),
            world.actor,
        )
    with pytest.raises(ValueError, match="reason"):
        world.catalog.add_price(
            AddServicePriceCommand(
                service_id=service_id,
                branch_id=BRANCH,
                payer_code="SELF",
                amount=Decimal("10"),
                effective_from=date(2026, 8, 1),
                reason="  ",
            ),
            world.actor,
        )
    # Isolation for reads of another hospital's price history / resolution.
    with pytest.raises(NotFoundError, match="Service not found"):
        world.catalog.list_prices(service_id, other_actor)
    with pytest.raises(NotFoundError, match="Service not found"):
        world.catalog.resolve_price(
            service_id, other_actor, branch_id=BRANCH, payer_code="SELF", on_date=date(2026, 7, 2)
        )
