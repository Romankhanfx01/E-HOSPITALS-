"""Step definitions for organization_admin.feature (ADM-001..ADM-004).

Runs against in-memory repositories so the business rules are verified locally;
real PostgreSQL effective-dating and deactivate-in-use constraints are covered in
``tests/integration/test_organization_postgres.py``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from pytest_bdd import given, parsers, then, when

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.commands import (
    AddServicePriceCommand,
    CreateDepartmentCommand,
    CreateDoctorCommand,
    CreateServiceCommand,
    CreateStaffCommand,
    UpdateHospitalProfileCommand,
    UpdateHospitalSettingsCommand,
)
from ehospital.modules.organization.application.errors import ConflictError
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
    make_branch,
    make_hospital,
)

PERMS = frozenset({"organization:read", "organization:manage"})


class OrgWorld:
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
        self.actor = ActingUser(
            user_id=USER,
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            roles=frozenset({"hospital_admin"}),
            permissions=PERMS,
            correlation_id="77777777-7777-7777-7777-777777777777",
        )
        self.service_id: UUID | None = None
        self.old_price: Decimal | None = None
        self.invoice_line: dict[str, object] = {}
        self.department_id: UUID | None = None
        self.error: Exception | None = None


@pytest.fixture
def world() -> OrgWorld:
    return OrgWorld()


@given("an administrator with the organization permission")
def administrator(world: OrgWorld) -> None:
    assert "organization:manage" in world.actor.permissions


@when("the hospital profile and a department are saved")
def save_profile_and_department(world: OrgWorld) -> None:
    world.admin.update_profile(
        UpdateHospitalProfileCommand(
            name="City General Hospital",
            legal_name="City General Hospital (Pvt) Ltd",
            timezone="Asia/Karachi",
            currency_code="PKR",
            address="1 Hospital Road",
            phone="021-0000000",
            email="info@city.example.pk",
            website="https://city.example.pk",
            logo_url=None,
            registration_no="REG-01",
            licence_no="LIC-01",
        ),
        world.actor,
    )
    world.admin.update_settings(
        UpdateHospitalSettingsCommand(
            settings=HospitalSettings(token_prefix="C", notification_channels=("INAPP", "SMS")),
            expected_version=1,
            reason="Initial configuration",
        ),
        world.actor,
    )
    department = world.admin.create_department(
        CreateDepartmentCommand(
            branch_id=BRANCH,
            code="MED",
            name="Medicine",
            department_type="CLINICAL",
            opd_days=("MON", "WED"),
            operating_hours={"MON": "09:00-13:00"},
        ),
        world.actor,
    )
    world.department_id = department.id


@then("the configuration is versioned and audit-logged")
def configuration_versioned_and_audited(world: OrgWorld) -> None:
    hospital = world.hospitals.hospitals[HOSPITAL]
    assert hospital.settings_version == 2
    assert hospital.settings.token_prefix == "C"
    history = world.admin.list_settings_history(world.actor)
    assert len(history) == 1
    assert history[0]["version"] == 2
    assert history[0]["reason"] == "Initial configuration"
    actions = [event.action for event in world.audit.events]
    assert "hospital:profile_update" in actions
    assert "hospital:settings_update" in actions
    assert "department:create" in actions
    for event in world.audit.events:
        assert str(event.hospital_id) == str(HOSPITAL)
        assert event.correlation_id == "77777777-7777-7777-7777-777777777777"
    assert world.department_id is not None
    assert world.departments.get(world.department_id) is not None


@given("a service price effective from a known date")
def known_price(world: OrgWorld) -> None:
    service = world.catalog.create_service(
        CreateServiceCommand(code="CONS-OPD", name="OPD Consultation", category="CONSULTATION"),
        world.actor,
    )
    world.service_id = service.id
    price = world.catalog.add_price(
        AddServicePriceCommand(
            service_id=service.id,
            branch_id=BRANCH,
            payer_code="SELF",
            amount=Decimal("1500.00"),
            effective_from=date(2026, 1, 1),
            reason="Initial tariff",
        ),
        world.actor,
    )
    world.old_price = price.amount


@given("an invoice line that used that price")
def invoice_line(world: OrgWorld) -> None:
    assert world.service_id is not None
    resolved = world.catalog.resolve_price(
        world.service_id,
        world.actor,
        branch_id=BRANCH,
        payer_code="SELF",
        on_date=date(2026, 3, 15),
    )
    assert resolved is not None
    # Billing snapshots the resolved unit price on the invoice line.
    world.invoice_line = {
        "service_id": world.service_id,
        "service_date": date(2026, 3, 15),
        "unit_price": resolved.amount,
    }


@when(parsers.parse("a new price of {amount} takes effect from {new_date}"))
def new_price_takes_effect(world: OrgWorld, amount: str, new_date: str) -> None:
    assert world.service_id is not None
    world.catalog.add_price(
        AddServicePriceCommand(
            service_id=world.service_id,
            branch_id=BRANCH,
            payer_code="SELF",
            amount=Decimal(amount),
            effective_from=date.fromisoformat(new_date),
            reason="Annual revision",
        ),
        world.actor,
    )


@then("the existing invoice line keeps the old price")
def invoice_line_keeps_old_price(world: OrgWorld) -> None:
    assert world.service_id is not None
    assert world.invoice_line["unit_price"] == Decimal("1500.00")
    history = world.catalog.list_prices(world.service_id, world.actor)
    assert len(history) == 2
    assert history[1].amount == Decimal("1500.00")  # closed row unchanged
    assert history[1].effective_to == date(2026, 7, 1)
    assert history[0].effective_to is None
    assert history[0].amount == Decimal("1800.00")
    before = world.catalog.resolve_price(
        world.service_id,
        world.actor,
        branch_id=BRANCH,
        payer_code="SELF",
        on_date=date(2026, 6, 30),
    )
    after = world.catalog.resolve_price(
        world.service_id,
        world.actor,
        branch_id=BRANCH,
        payer_code="SELF",
        on_date=date(2026, 7, 1),
    )
    assert before is not None and before.amount == world.old_price
    assert after is not None and after.amount == Decimal("1800.00")


@given("a doctor whose registration expires soon")
def doctor_expiring_soon(world: OrgWorld) -> None:
    today = datetime.now(UTC).date()
    staff = world.workforce.create_staff(
        CreateStaffCommand(
            branch_id=BRANCH,
            employee_no="EMP-001",
            full_name="Dr Ayesha Khan",
            designation="Consultant",
        ),
        world.actor,
    )
    world.workforce.create_doctor(
        CreateDoctorCommand(
            staff_id=staff.id,
            registration_no="PMC-12345",
            credential_expiry=today + timedelta(days=15),
            specialty="Medicine",
            consultation_fee=Decimal("2000.00"),
            credential_alert_days=30,
        ),
        world.actor,
    )


@then("an advance alert is raised")
def advance_alert_raised(world: OrgWorld) -> None:
    alerts = world.workforce.credential_alerts(world.actor)
    assert len(alerts) == 1
    assert alerts[0]["registration_no"] == "PMC-12345"
    assert alerts[0]["status"] == "EXPIRING"
    assert int(str(alerts[0]["days_remaining"])) <= 30


@given("a department used by an appointment")
def department_used_by_appointment(world: OrgWorld) -> None:
    department = world.admin.create_department(
        CreateDepartmentCommand(branch_id=BRANCH, code="MED", name="Medicine"),
        world.actor,
    )
    world.department_id = department.id
    # An appointment (via schedule/visit references) marks the department in use.
    world.departments.in_use.add(department.id)


@when("an administrator tries to remove it")
def try_remove_department(world: OrgWorld) -> None:
    assert world.department_id is not None
    try:
        world.admin.delete_department(world.department_id, world.actor)
    except ConflictError as exc:
        world.error = exc


@then("removal is rejected and deactivation succeeds")
def removal_rejected_deactivation_succeeds(world: OrgWorld) -> None:
    assert world.department_id is not None
    assert isinstance(world.error, ConflictError)
    assert "deactivate it instead" in str(world.error)
    assert world.departments.get(world.department_id) is not None
    deactivated = world.admin.deactivate_department(world.department_id, world.actor)
    assert deactivated.status.value == "INACTIVE"
    assert world.departments.get(world.department_id).status.value == "INACTIVE"  # type: ignore[union-attr]
    assert world.audit.events[-1].action == "department:deactivate"
