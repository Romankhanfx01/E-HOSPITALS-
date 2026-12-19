"""In-memory Organization repositories and helpers shared by unit, API and BDD tests."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.errors import ConflictError
from ehospital.modules.organization.domain.branch import Branch
from ehospital.modules.organization.domain.department import Department
from ehospital.modules.organization.domain.hospital import Hospital
from ehospital.modules.organization.domain.ports import (
    BranchRepository,
    DepartmentRepository,
    DoctorRepository,
    HospitalRepository,
    ServicePriceRepository,
    ServiceRepository,
    StaffRepository,
    UserDirectoryPort,
)
from ehospital.modules.organization.domain.service import Service, ServicePrice
from ehospital.modules.organization.domain.staff import Doctor, Staff
from ehospital.shared.audit import AuditEvent

HOSPITAL = UUID("11111111-1111-1111-1111-111111111111")
OTHER_HOSPITAL = UUID("22222222-2222-2222-2222-222222222222")
BRANCH = UUID("33333333-3333-3333-3333-333333333333")
OTHER_BRANCH = UUID("44444444-4444-4444-4444-444444444444")
USER = UUID("55555555-5555-5555-5555-555555555555")

ALL_ORG_PERMS = frozenset({"organization:read", "organization:manage"})


def make_actor(
    *,
    user_id: UUID = USER,
    hospital_id: UUID = HOSPITAL,
    branch_id: UUID = BRANCH,
    permissions: frozenset[str] = ALL_ORG_PERMS,
    roles: frozenset[str] = frozenset({"hospital_admin"}),
) -> ActingUser:
    return ActingUser(
        user_id=user_id,
        hospital_id=hospital_id,
        branch_id=branch_id,
        roles=roles,
        permissions=permissions,
        correlation_id=str(uuid4()),
    )


def make_hospital(hospital_id: UUID = HOSPITAL) -> Hospital:
    return Hospital(
        id=hospital_id,
        code="HOSP",
        name="Synthetic General Hospital",
        legal_name="Synthetic General Hospital (Pvt) Ltd",
    )


def make_branch(branch_id: UUID = BRANCH, hospital_id: UUID = HOSPITAL) -> Branch:
    return Branch(
        id=branch_id,
        hospital_id=hospital_id,
        code="MAIN",
        name="Main Campus",
    )


class MemoryAuditWriter:
    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    def append(self, event: AuditEvent) -> None:
        self.events.append(event)


class MemoryHospitalRepository(HospitalRepository):
    def __init__(self) -> None:
        self.hospitals: dict[UUID, Hospital] = {}
        self.history: list[dict[str, object]] = []
        self.fail_next_save: bool = False

    def get(self, hospital_id: UUID) -> Hospital | None:
        return self.hospitals.get(hospital_id)

    def save_profile(self, hospital: Hospital) -> None:
        self.hospitals[hospital.id] = hospital

    def save_settings(
        self,
        hospital: Hospital,
        *,
        changed_by: UUID,
        reason: str | None,
        expected_version: int,
    ) -> None:
        if self.fail_next_save or hospital.settings_version != expected_version + 1:
            raise ConflictError("Hospital settings were modified concurrently; retry")
        self.hospitals[hospital.id] = hospital
        self.history.append(
            {
                "version": hospital.settings_version,
                "settings": hospital.settings.to_dict(),
                "changed_by": str(changed_by),
                "changed_at": datetime.now(UTC).isoformat(),
                "reason": reason,
            }
        )

    def list_settings_history(self, hospital_id: UUID) -> Sequence[dict[str, object]]:
        return list(reversed(self.history))


class MemoryBranchRepository(BranchRepository):
    def __init__(self) -> None:
        self.branches: dict[UUID, Branch] = {}

    def add(self, branch: Branch) -> None:
        self.branches[branch.id] = branch

    def get(self, branch_id: UUID) -> Branch | None:
        return self.branches.get(branch_id)

    def get_by_code(self, hospital_id: UUID, code: str) -> Branch | None:
        return next(
            (b for b in self.branches.values() if b.hospital_id == hospital_id and b.code == code),
            None,
        )

    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Branch]:
        return [b for b in self.branches.values() if b.hospital_id == hospital_id]

    def save(self, branch: Branch) -> None:
        self.branches[branch.id] = branch


class MemoryDepartmentRepository(DepartmentRepository):
    def __init__(self) -> None:
        self.departments: dict[UUID, Department] = {}
        self.in_use: set[UUID] = set()

    def add(self, department: Department) -> None:
        self.departments[department.id] = department

    def get(self, department_id: UUID) -> Department | None:
        return self.departments.get(department_id)

    def get_by_code(self, branch_id: UUID, code: str) -> Department | None:
        return next(
            (d for d in self.departments.values() if d.branch_id == branch_id and d.code == code),
            None,
        )

    def list_by_hospital(
        self, hospital_id: UUID, branch_id: UUID | None = None
    ) -> Sequence[Department]:
        return [
            d
            for d in self.departments.values()
            if d.hospital_id == hospital_id and (branch_id is None or d.branch_id == branch_id)
        ]

    def save(self, department: Department) -> None:
        self.departments[department.id] = department

    def delete(self, department_id: UUID) -> None:
        self.departments.pop(department_id, None)

    def is_in_use(self, department_id: UUID) -> bool:
        return department_id in self.in_use


class MemoryStaffRepository(StaffRepository):
    def __init__(self) -> None:
        self.staff: dict[UUID, Staff] = {}
        self.cnics: dict[str, UUID] = {}

    @staticmethod
    def _digits(cnic: str) -> str:
        return "".join(ch for ch in cnic if ch.isdigit())

    def add(self, staff: Staff, *, cnic: str | None = None) -> None:
        self.staff[staff.id] = staff
        if cnic:
            self.cnics[self._digits(cnic)] = staff.id

    def get(self, staff_id: UUID) -> Staff | None:
        return self.staff.get(staff_id)

    def get_by_employee_no(self, hospital_id: UUID, employee_no: str) -> Staff | None:
        return next(
            (
                s
                for s in self.staff.values()
                if s.hospital_id == hospital_id and s.employee_no == employee_no
            ),
            None,
        )

    def find_by_cnic(
        self, hospital_id: UUID, cnic: str, *, exclude_staff_id: UUID | None = None
    ) -> Staff | None:
        staff_id = self.cnics.get(self._digits(cnic))
        if staff_id is None or staff_id == exclude_staff_id:
            return None
        staff = self.staff.get(staff_id)
        if staff is None or staff.hospital_id != hospital_id:
            return None
        return staff

    def list_by_hospital(
        self,
        hospital_id: UUID,
        *,
        branch_id: UUID | None = None,
        department_id: UUID | None = None,
    ) -> Sequence[Staff]:
        return [
            s
            for s in self.staff.values()
            if s.hospital_id == hospital_id
            and (branch_id is None or s.branch_id == branch_id)
            and (department_id is None or s.department_id == department_id)
        ]

    def save(self, staff: Staff) -> None:
        self.staff[staff.id] = staff


class MemoryDoctorRepository(DoctorRepository):
    def __init__(self) -> None:
        self.doctors: dict[UUID, Doctor] = {}

    def add(self, doctor: Doctor) -> None:
        self.doctors[doctor.id] = doctor

    def get(self, doctor_id: UUID) -> Doctor | None:
        return self.doctors.get(doctor_id)

    def get_by_staff(self, staff_id: UUID) -> Doctor | None:
        return next((d for d in self.doctors.values() if d.staff_id == staff_id), None)

    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Doctor]:
        return [d for d in self.doctors.values() if d.hospital_id == hospital_id]

    def save(self, doctor: Doctor) -> None:
        self.doctors[doctor.id] = doctor


class MemoryServiceRepository(ServiceRepository):
    def __init__(self) -> None:
        self.services: dict[UUID, Service] = {}
        self.in_use: set[UUID] = set()

    def add(self, service: Service) -> None:
        self.services[service.id] = service

    def get(self, service_id: UUID) -> Service | None:
        return self.services.get(service_id)

    def get_by_code(self, hospital_id: UUID, code: str) -> Service | None:
        return next(
            (s for s in self.services.values() if s.hospital_id == hospital_id and s.code == code),
            None,
        )

    def list_by_hospital(
        self, hospital_id: UUID, *, category: str | None = None, status: str | None = None
    ) -> Sequence[Service]:
        return [
            s
            for s in self.services.values()
            if s.hospital_id == hospital_id
            and (category is None or s.category == category)
            and (status is None or s.status.value == status)
        ]

    def save(self, service: Service) -> None:
        self.services[service.id] = service

    def delete(self, service_id: UUID) -> None:
        self.services.pop(service_id, None)

    def is_in_use(self, service_id: UUID) -> bool:
        return service_id in self.in_use


class MemoryServicePriceRepository(ServicePriceRepository):
    def __init__(self) -> None:
        self.prices: dict[UUID, ServicePrice] = {}

    def get(self, price_id: UUID) -> ServicePrice | None:
        return self.prices.get(price_id)

    def get_current(
        self, service_id: UUID, branch_id: UUID, payer_code: str
    ) -> ServicePrice | None:
        open_rows = [
            p
            for p in self.prices.values()
            if p.service_id == service_id
            and p.branch_id == branch_id
            and p.payer_code == payer_code
            and p.effective_to is None
        ]
        if not open_rows:
            return None
        return max(open_rows, key=lambda p: p.effective_from)

    def list_history(
        self,
        service_id: UUID,
        *,
        branch_id: UUID | None = None,
        payer_code: str | None = None,
    ) -> Sequence[ServicePrice]:
        rows = [
            p
            for p in self.prices.values()
            if p.service_id == service_id
            and (branch_id is None or p.branch_id == branch_id)
            and (payer_code is None or p.payer_code == payer_code)
        ]
        return sorted(rows, key=lambda p: (p.effective_from, p.created_at), reverse=True)

    def add_replacing_current(
        self, new_price: ServicePrice, *, current_price_id: UUID | None
    ) -> None:
        if current_price_id is not None:
            current = self.prices[current_price_id]
            self.prices[current_price_id] = ServicePrice(
                id=current.id,
                service_id=current.service_id,
                branch_id=current.branch_id,
                payer_code=current.payer_code,
                amount=current.amount,
                effective_from=current.effective_from,
                effective_to=new_price.effective_from,
                change_reason=current.change_reason,
                created_by=current.created_by,
                created_at=current.created_at,
            )
        self.prices[new_price.id] = new_price

    def resolve(
        self, service_id: UUID, branch_id: UUID, payer_code: str, on_date: date
    ) -> ServicePrice | None:
        matches = [
            p
            for p in self.prices.values()
            if p.service_id == service_id
            and p.branch_id == branch_id
            and p.payer_code == payer_code
            and p.is_effective_on(on_date)
        ]
        if not matches:
            return None
        return max(matches, key=lambda p: p.effective_from)


class MemoryUserDirectory(UserDirectoryPort):
    def __init__(self) -> None:
        self.users: set[tuple[UUID, UUID]] = set()

    def user_in_hospital(self, user_id: UUID, hospital_id: UUID) -> bool:
        return (user_id, hospital_id) in self.users
