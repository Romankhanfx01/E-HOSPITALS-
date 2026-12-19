"""Hospital profile, settings, branches and departments (ADM-001, ADM-004)."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.commands import (
    CreateBranchCommand,
    CreateDepartmentCommand,
    UpdateBranchCommand,
    UpdateDepartmentCommand,
    UpdateHospitalProfileCommand,
    UpdateHospitalSettingsCommand,
)
from ehospital.modules.organization.application.errors import ConflictError, NotFoundError
from ehospital.modules.organization.application.services.base import AuditedService
from ehospital.modules.organization.domain.branch import Branch
from ehospital.modules.organization.domain.department import Department
from ehospital.modules.organization.domain.hospital import Hospital
from ehospital.modules.organization.domain.ports import (
    BranchRepository,
    DepartmentRepository,
    HospitalRepository,
    UserDirectoryPort,
)
from ehospital.shared.audit import AuditWriter


class HospitalAdminService(AuditedService):
    def __init__(
        self,
        *,
        hospital_repo: HospitalRepository,
        branch_repo: BranchRepository,
        department_repo: DepartmentRepository,
        user_directory: UserDirectoryPort,
        audit_writer: AuditWriter | None = None,
    ) -> None:
        super().__init__(audit_writer)
        self._hospitals = hospital_repo
        self._branches = branch_repo
        self._departments = department_repo
        self._users = user_directory

    def _hospital(self, actor: ActingUser) -> Hospital:
        hospital = self._hospitals.get(actor.hospital_id)
        if hospital is None:
            raise NotFoundError("Hospital not found")
        return hospital

    def get_hospital(self, actor: ActingUser) -> Hospital:
        self.require(actor, "organization:read")
        return self._hospital(actor)

    def update_profile(self, cmd: UpdateHospitalProfileCommand, actor: ActingUser) -> Hospital:
        self.require(actor, "organization:manage")
        hospital = self._hospital(actor)
        before = self._profile_dict(hospital)
        hospital.apply_profile(
            name=cmd.name,
            legal_name=cmd.legal_name,
            timezone=cmd.timezone,
            currency_code=cmd.currency_code,
            address=cmd.address,
            phone=cmd.phone,
            email=cmd.email,
            website=cmd.website,
            logo_url=cmd.logo_url,
            registration_no=cmd.registration_no,
            licence_no=cmd.licence_no,
        )
        self._hospitals.save_profile(hospital)
        self.audit(
            actor,
            "hospital:profile_update",
            "hospitals",
            hospital.id,
            before=before,
            after=self._profile_dict(hospital),
        )
        return hospital

    def update_settings(self, cmd: UpdateHospitalSettingsCommand, actor: ActingUser) -> Hospital:
        self.require(actor, "organization:manage")
        hospital = self._hospital(actor)
        current_version = hospital.settings_version
        if cmd.expected_version is not None and cmd.expected_version != current_version:
            raise ConflictError("Hospital settings were modified by another user; reload and retry")
        before = hospital.settings.to_dict()
        hospital.apply_settings(cmd.settings)
        # The repository re-checks the version atomically and closes the prior row.
        self._hospitals.save_settings(
            hospital,
            changed_by=actor.user_id,
            reason=cmd.reason,
            expected_version=current_version,
        )
        self.audit(
            actor,
            "hospital:settings_update",
            "hospitals",
            hospital.id,
            before=before,
            after=hospital.settings.to_dict(),
            reason=cmd.reason,
        )
        return hospital

    def list_settings_history(self, actor: ActingUser) -> Sequence[dict[str, object]]:
        self.require(actor, "organization:read")
        return self._hospitals.list_settings_history(actor.hospital_id)

    def list_branches(self, actor: ActingUser) -> Sequence[Branch]:
        self.require(actor, "organization:read")
        return self._branches.list_by_hospital(actor.hospital_id)

    def create_branch(self, cmd: CreateBranchCommand, actor: ActingUser) -> Branch:
        self.require(actor, "organization:manage")
        branch = Branch.create(
            hospital_id=actor.hospital_id,
            code=cmd.code,
            name=cmd.name,
            address=cmd.address,
            phone=cmd.phone,
        )
        if self._branches.get_by_code(actor.hospital_id, branch.code) is not None:
            raise ConflictError(f"Branch code '{branch.code}' already exists")
        self._branches.add(branch)
        self.audit(actor, "branch:create", "branches", branch.id, after=self._branch_dict(branch))
        return branch

    def _owned_branch(self, branch_id: UUID, actor: ActingUser) -> Branch:
        branch = self._branches.get(branch_id)
        if branch is None or branch.hospital_id != actor.hospital_id:
            raise NotFoundError("Branch not found")
        return branch

    def update_branch(self, cmd: UpdateBranchCommand, actor: ActingUser) -> Branch:
        self.require(actor, "organization:manage")
        branch = self._owned_branch(cmd.branch_id, actor)
        before = self._branch_dict(branch)
        branch.update(name=cmd.name, address=cmd.address, phone=cmd.phone)
        self._branches.save(branch)
        self.audit(
            actor,
            "branch:update",
            "branches",
            branch.id,
            before=before,
            after=self._branch_dict(branch),
        )
        return branch

    def deactivate_branch(self, branch_id: UUID, actor: ActingUser) -> Branch:
        self.require(actor, "organization:manage")
        branch = self._owned_branch(branch_id, actor)
        if branch.id == actor.branch_id:
            raise ConflictError("Cannot deactivate the branch of the current session")
        if branch.status.value == "INACTIVE":
            return branch
        before = self._branch_dict(branch)
        branch.deactivate()
        self._branches.save(branch)
        self.audit(
            actor,
            "branch:deactivate",
            "branches",
            branch.id,
            before=before,
            after=self._branch_dict(branch),
        )
        return branch

    # ------------------------------------------------------------------ departments

    def list_departments(
        self, actor: ActingUser, branch_id: UUID | None = None
    ) -> Sequence[Department]:
        self.require(actor, "organization:read")
        return self._departments.list_by_hospital(actor.hospital_id, branch_id)

    def _owned_department(self, department_id: UUID, actor: ActingUser) -> Department:
        department = self._departments.get(department_id)
        if department is None or department.hospital_id != actor.hospital_id:
            raise NotFoundError("Department not found")
        return department

    def _check_head(self, head_user_id: UUID | None, hospital_id: UUID) -> None:
        if head_user_id is not None and not self._users.user_in_hospital(head_user_id, hospital_id):
            raise ValueError("Head user does not belong to this hospital")

    def create_department(self, cmd: CreateDepartmentCommand, actor: ActingUser) -> Department:
        self.require(actor, "organization:manage")
        branch = self._owned_branch(cmd.branch_id, actor)
        self._check_head(cmd.head_user_id, actor.hospital_id)
        department = Department.create(
            hospital_id=actor.hospital_id,
            branch_id=branch.id,
            code=cmd.code,
            name=cmd.name,
            department_type=cmd.department_type,
            head_user_id=cmd.head_user_id,
            opd_days=cmd.opd_days,
            operating_hours=cmd.operating_hours,
        )
        if self._departments.get_by_code(branch.id, department.code) is not None:
            raise ConflictError(f"Department code '{department.code}' already exists")
        self._departments.add(department)
        self.audit(
            actor,
            "department:create",
            "departments",
            department.id,
            after=self._department_dict(department),
        )
        return department

    def update_department(self, cmd: UpdateDepartmentCommand, actor: ActingUser) -> Department:
        self.require(actor, "organization:manage")
        department = self._owned_department(cmd.department_id, actor)
        self._check_head(cmd.head_user_id, actor.hospital_id)
        before = self._department_dict(department)
        department.update(
            name=cmd.name,
            department_type=cmd.department_type,
            head_user_id=cmd.head_user_id,
            opd_days=cmd.opd_days,
            operating_hours=cmd.operating_hours,
        )
        self._departments.save(department)
        self.audit(
            actor,
            "department:update",
            "departments",
            department.id,
            before=before,
            after=self._department_dict(department),
        )
        return department

    def deactivate_department(self, department_id: UUID, actor: ActingUser) -> Department:
        self.require(actor, "organization:manage")
        department = self._owned_department(department_id, actor)
        if not department.is_active:
            return department
        before = self._department_dict(department)
        department.deactivate()
        self._departments.save(department)
        self.audit(
            actor,
            "department:deactivate",
            "departments",
            department.id,
            before=before,
            after=self._department_dict(department),
        )
        return department

    def delete_department(self, department_id: UUID, actor: ActingUser) -> None:
        """ADM-004: once used in any transaction the department is deactivated, never deleted."""
        self.require(actor, "organization:manage")
        department = self._owned_department(department_id, actor)
        if self._departments.is_in_use(department.id):
            raise ConflictError("Department is in use; deactivate it instead")
        before = self._department_dict(department)
        self._departments.delete(department.id)
        self.audit(actor, "department:delete", "departments", department.id, before=before)

    @staticmethod
    def _profile_dict(hospital: Hospital) -> dict[str, object]:
        return {
            "name": hospital.name,
            "legal_name": hospital.legal_name,
            "timezone": hospital.timezone,
            "currency_code": hospital.currency_code,
            "address": hospital.address,
            "phone": hospital.phone,
            "email": hospital.email,
            "website": hospital.website,
            "logo_url": hospital.logo_url,
            "registration_no": hospital.registration_no,
            "licence_no": hospital.licence_no,
        }

    @staticmethod
    def _branch_dict(branch: Branch) -> dict[str, object]:
        return {
            "code": branch.code,
            "name": branch.name,
            "address": branch.address,
            "phone": branch.phone,
            "status": branch.status.value,
        }

    @staticmethod
    def _department_dict(department: Department) -> dict[str, object]:
        return {
            "branch_id": str(department.branch_id),
            "code": department.code,
            "name": department.name,
            "department_type": department.department_type,
            "head_user_id": str(department.head_user_id) if department.head_user_id else None,
            "opd_days": list(department.opd_days),
            "operating_hours": dict(department.operating_hours),
            "status": department.status.value,
        }
