"""Repository ports for the Organization module."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID

from ehospital.modules.organization.domain.branch import Branch
from ehospital.modules.organization.domain.department import Department
from ehospital.modules.organization.domain.hospital import Hospital
from ehospital.modules.organization.domain.schedule import DoctorLeave, ScheduleSession
from ehospital.modules.organization.domain.service import Service, ServicePrice
from ehospital.modules.organization.domain.staff import Doctor, Staff


class HospitalRepository(ABC):
    @abstractmethod
    def get(self, hospital_id: UUID) -> Hospital | None: ...
    @abstractmethod
    def save_profile(self, hospital: Hospital) -> None: ...
    @abstractmethod
    def save_settings(
        self, hospital: Hospital, *, changed_by: UUID, reason: str | None, expected_version: int
    ) -> None: ...  # noqa: E501
    @abstractmethod
    def list_settings_history(self, hospital_id: UUID) -> Sequence[dict[str, object]]: ...


class BranchRepository(ABC):
    @abstractmethod
    def add(self, branch: Branch) -> None: ...
    @abstractmethod
    def get(self, branch_id: UUID) -> Branch | None: ...
    @abstractmethod
    def get_by_code(self, hospital_id: UUID, code: str) -> Branch | None: ...
    @abstractmethod
    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Branch]: ...
    @abstractmethod
    def save(self, branch: Branch) -> None: ...


class DepartmentRepository(ABC):
    @abstractmethod
    def add(self, department: Department) -> None: ...
    @abstractmethod
    def get(self, department_id: UUID) -> Department | None: ...
    @abstractmethod
    def get_by_code(self, branch_id: UUID, code: str) -> Department | None: ...
    @abstractmethod
    def list_by_hospital(
        self, hospital_id: UUID, branch_id: UUID | None = None
    ) -> Sequence[Department]: ...  # noqa: E501
    @abstractmethod
    def save(self, department: Department) -> None: ...
    @abstractmethod
    def delete(self, department_id: UUID) -> None: ...
    @abstractmethod
    def is_in_use(self, department_id: UUID) -> bool: ...


class StaffRepository(ABC):
    @abstractmethod
    def add(self, staff: Staff, *, cnic: str | None = None) -> None: ...
    @abstractmethod
    def get(self, staff_id: UUID) -> Staff | None: ...
    @abstractmethod
    def get_by_employee_no(self, hospital_id: UUID, employee_no: str) -> Staff | None: ...
    @abstractmethod
    def find_by_cnic(
        self, hospital_id: UUID, cnic: str, *, exclude_staff_id: UUID | None = None
    ) -> Staff | None: ...  # noqa: E501
    @abstractmethod
    def list_by_hospital(
        self, hospital_id: UUID, *, branch_id: UUID | None = None, department_id: UUID | None = None
    ) -> Sequence[Staff]: ...  # noqa: E501
    @abstractmethod
    def save(self, staff: Staff) -> None: ...


class DoctorRepository(ABC):
    @abstractmethod
    def add(self, doctor: Doctor) -> None: ...
    @abstractmethod
    def get(self, doctor_id: UUID) -> Doctor | None: ...
    @abstractmethod
    def get_by_staff(self, staff_id: UUID) -> Doctor | None: ...
    @abstractmethod
    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Doctor]: ...
    @abstractmethod
    def save(self, doctor: Doctor) -> None: ...


class ServiceRepository(ABC):
    @abstractmethod
    def add(self, service: Service) -> None: ...
    @abstractmethod
    def get(self, service_id: UUID) -> Service | None: ...
    @abstractmethod
    def get_by_code(self, hospital_id: UUID, code: str) -> Service | None: ...
    @abstractmethod
    def list_by_hospital(
        self, hospital_id: UUID, *, category: str | None = None, status: str | None = None
    ) -> Sequence[Service]: ...  # noqa: E501
    @abstractmethod
    def save(self, service: Service) -> None: ...
    @abstractmethod
    def delete(self, service_id: UUID) -> None: ...
    @abstractmethod
    def is_in_use(self, service_id: UUID) -> bool: ...


class ServicePriceRepository(ABC):
    @abstractmethod
    def get(self, price_id: UUID) -> ServicePrice | None: ...
    @abstractmethod
    def get_current(
        self, service_id: UUID, branch_id: UUID, payer_code: str
    ) -> ServicePrice | None: ...  # noqa: E501
    @abstractmethod
    def list_history(
        self, service_id: UUID, *, branch_id: UUID | None = None, payer_code: str | None = None
    ) -> Sequence[ServicePrice]: ...  # noqa: E501
    @abstractmethod
    def add_replacing_current(
        self, new_price: ServicePrice, *, current_price_id: UUID | None
    ) -> None: ...  # noqa: E501
    @abstractmethod
    def resolve(
        self, service_id: UUID, branch_id: UUID, payer_code: str, on_date: date
    ) -> ServicePrice | None: ...  # noqa: E501


class ScheduleRepository(ABC):
    @abstractmethod
    def add(self, schedule: ScheduleSession) -> None: ...
    @abstractmethod
    def get(self, schedule_id: UUID) -> ScheduleSession | None: ...
    @abstractmethod
    def list_by_scope(
        self,
        hospital_id: UUID,
        branch_id: UUID,
        *,
        doctor_id: UUID | None = None,
        active_only: bool = True,
    ) -> Sequence[ScheduleSession]: ...  # noqa: E501
    @abstractmethod
    def save(self, schedule: ScheduleSession, *, expected_version: int | None = None) -> None: ...
    @abstractmethod
    def delete(self, schedule_id: UUID) -> None: ...


class LeaveRepository(ABC):
    @abstractmethod
    def add(self, leave: DoctorLeave) -> None: ...
    @abstractmethod
    def get(self, leave_id: UUID) -> DoctorLeave | None: ...
    @abstractmethod
    def list_by_scope(
        self,
        hospital_id: UUID,
        branch_id: UUID,
        *,
        doctor_id: UUID | None = None,
        from_at: datetime | None = None,
        to_at: datetime | None = None,
    ) -> Sequence[DoctorLeave]: ...  # noqa: E501
    @abstractmethod
    def delete(self, leave_id: UUID) -> None: ...


class UserDirectoryPort(ABC):
    @abstractmethod
    def user_in_hospital(self, user_id: UUID, hospital_id: UUID) -> bool: ...
