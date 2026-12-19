"""Staff and doctor administration with registration-expiry alerts (ADM-001, ADM-003)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.commands import (
    CreateDoctorCommand,
    CreateStaffCommand,
    UpdateDoctorCommand,
    UpdateStaffCommand,
)
from ehospital.modules.organization.application.errors import ConflictError, NotFoundError
from ehospital.modules.organization.application.services.base import AuditedService
from ehospital.modules.organization.domain.ports import (
    BranchRepository,
    DepartmentRepository,
    DoctorRepository,
    StaffRepository,
)
from ehospital.modules.organization.domain.staff import (
    CredentialStatus,
    Doctor,
    Staff,
    normalize_cnic,
)
from ehospital.shared.audit import AuditWriter


class WorkforceService(AuditedService):
    def __init__(
        self,
        *,
        staff_repo: StaffRepository,
        doctor_repo: DoctorRepository,
        branch_repo: BranchRepository,
        department_repo: DepartmentRepository,
        audit_writer: AuditWriter | None = None,
    ) -> None:
        super().__init__(audit_writer)
        self._staff = staff_repo
        self._doctors = doctor_repo
        self._branches = branch_repo
        self._departments = department_repo

    def _require_branch(self, branch_id: UUID, actor: ActingUser) -> None:
        branch = self._branches.get(branch_id)
        if branch is None or branch.hospital_id != actor.hospital_id:
            raise NotFoundError("Branch not found")

    def _require_department(self, department_id: UUID | None, actor: ActingUser) -> None:
        if department_id is None:
            return
        department = self._departments.get(department_id)
        if department is None or department.hospital_id != actor.hospital_id:
            raise NotFoundError("Department not found")

    # ------------------------------------------------------------------ staff

    def list_staff(
        self,
        actor: ActingUser,
        *,
        branch_id: UUID | None = None,
        department_id: UUID | None = None,
    ) -> Sequence[Staff]:
        self.require(actor, "organization:read")
        return self._staff.list_by_hospital(
            actor.hospital_id, branch_id=branch_id, department_id=department_id
        )

    def create_staff(self, cmd: CreateStaffCommand, actor: ActingUser) -> Staff:
        self.require(actor, "organization:manage")
        self._require_branch(cmd.branch_id, actor)
        self._require_department(cmd.department_id, actor)
        staff = Staff.create(
            hospital_id=actor.hospital_id,
            branch_id=cmd.branch_id,
            employee_no=cmd.employee_no,
            full_name=cmd.full_name,
            department_id=cmd.department_id,
            phone=cmd.phone,
            email=cmd.email,
            designation=cmd.designation,
            joining_date=cmd.joining_date,
            cnic=cmd.cnic,
        )
        if self._staff.get_by_employee_no(actor.hospital_id, staff.employee_no) is not None:
            raise ConflictError(f"Employee number '{staff.employee_no}' already exists")
        if cmd.cnic and cmd.cnic.strip():
            cnic = normalize_cnic(cmd.cnic)
            if self._staff.find_by_cnic(actor.hospital_id, cnic) is not None:
                raise ConflictError("A staff member with this CNIC already exists")
        self._staff.add(staff, cnic=cmd.cnic.strip() if cmd.cnic and cmd.cnic.strip() else None)
        self.audit(actor, "staff:create", "staff", staff.id, after=self._staff_dict(staff))
        return staff

    def _owned_staff(self, staff_id: UUID, actor: ActingUser) -> Staff:
        staff = self._staff.get(staff_id)
        if staff is None or staff.hospital_id != actor.hospital_id:
            raise NotFoundError("Staff member not found")
        return staff

    def update_staff(self, cmd: UpdateStaffCommand, actor: ActingUser) -> Staff:
        self.require(actor, "organization:manage")
        staff = self._owned_staff(cmd.staff_id, actor)
        self._require_department(cmd.department_id, actor)
        before = self._staff_dict(staff)
        staff.update(
            full_name=cmd.full_name,
            department_id=cmd.department_id,
            phone=cmd.phone,
            email=cmd.email,
            designation=cmd.designation,
        )
        self._staff.save(staff)
        self.audit(
            actor,
            "staff:update",
            "staff",
            staff.id,
            before=before,
            after=self._staff_dict(staff),
        )
        return staff

    def deactivate_staff(self, staff_id: UUID, actor: ActingUser) -> Staff:
        self.require(actor, "organization:manage")
        staff = self._owned_staff(staff_id, actor)
        if staff.user_id == actor.user_id:
            raise ConflictError("Cannot deactivate your own staff record")
        if staff.status.value == "INACTIVE":
            return staff
        before = self._staff_dict(staff)
        staff.deactivate()
        self._staff.save(staff)
        self.audit(
            actor,
            "staff:deactivate",
            "staff",
            staff.id,
            before=before,
            after=self._staff_dict(staff),
        )
        return staff

    # ------------------------------------------------------------------ doctors

    def list_doctors(self, actor: ActingUser) -> Sequence[Doctor]:
        self.require(actor, "organization:read")
        return self._doctors.list_by_hospital(actor.hospital_id)

    def create_doctor(self, cmd: CreateDoctorCommand, actor: ActingUser) -> Doctor:
        self.require(actor, "organization:manage")
        staff = self._owned_staff(cmd.staff_id, actor)
        if self._doctors.get_by_staff(staff.id) is not None:
            raise ConflictError("Staff member is already registered as a doctor")
        doctor = Doctor.create(
            staff_id=staff.id,
            hospital_id=actor.hospital_id,
            branch_id=staff.branch_id,
            registration_no=cmd.registration_no,
            credential_expiry=cmd.credential_expiry,
            specialty=cmd.specialty,
            qualification=cmd.qualification,
            consultation_fee=cmd.consultation_fee,
            credential_alert_days=cmd.credential_alert_days,
        )
        self._doctors.add(doctor)
        self.audit(actor, "doctor:create", "doctors", doctor.id, after=self._doctor_dict(doctor))
        return doctor

    def _owned_doctor(self, doctor_id: UUID, actor: ActingUser) -> Doctor:
        doctor = self._doctors.get(doctor_id)
        if doctor is None or doctor.hospital_id != actor.hospital_id:
            raise NotFoundError("Doctor not found")
        return doctor

    def update_doctor(self, cmd: UpdateDoctorCommand, actor: ActingUser) -> Doctor:
        self.require(actor, "organization:manage")
        doctor = self._owned_doctor(cmd.doctor_id, actor)
        before = self._doctor_dict(doctor)
        doctor.update_credentials(
            registration_no=cmd.registration_no,
            credential_expiry=cmd.credential_expiry,
            specialty=cmd.specialty,
            qualification=cmd.qualification,
            consultation_fee=cmd.consultation_fee,
            credential_alert_days=cmd.credential_alert_days,
        )
        self._doctors.save(doctor)
        self.audit(
            actor,
            "doctor:update",
            "doctors",
            doctor.id,
            before=before,
            after=self._doctor_dict(doctor),
        )
        return doctor

    def deactivate_doctor(self, doctor_id: UUID, actor: ActingUser) -> Doctor:
        self.require(actor, "organization:manage")
        doctor = self._owned_doctor(doctor_id, actor)
        if doctor.status.value == "INACTIVE":
            return doctor
        before = self._doctor_dict(doctor)
        doctor.deactivate()
        self._doctors.save(doctor)
        self.audit(
            actor,
            "doctor:deactivate",
            "doctors",
            doctor.id,
            before=before,
            after=self._doctor_dict(doctor),
        )
        return doctor

    def credential_alerts(
        self, actor: ActingUser, on_date: date | None = None
    ) -> Sequence[dict[str, object]]:
        """ADM-003 advance alerts for expiring or expired registrations.

        Whether an expired registration blocks booking is policy TBD-05 (Phase 2).
        """
        self.require(actor, "organization:read")
        today = on_date or datetime.now(UTC).date()
        alerts: list[dict[str, object]] = []
        for doctor in self._doctors.list_by_hospital(actor.hospital_id):
            if doctor.status.value != "ACTIVE":
                continue
            status = doctor.credential_status(today)
            if status in (CredentialStatus.EXPIRING, CredentialStatus.EXPIRED):
                alerts.append(
                    {
                        "doctor_id": str(doctor.id),
                        "staff_id": str(doctor.staff_id),
                        "registration_no": doctor.registration_no,
                        "credential_expiry": doctor.credential_expiry.isoformat(),
                        "days_remaining": (doctor.credential_expiry - today).days,
                        "status": status.value,
                        "alert_days": doctor.credential_alert_days,
                    }
                )
        alerts.sort(key=lambda row: (str(row["credential_expiry"]), str(row["doctor_id"])))
        return alerts

    @staticmethod
    def _staff_dict(staff: Staff) -> dict[str, object]:
        return {
            "branch_id": str(staff.branch_id),
            "employee_no": staff.employee_no,
            "full_name": staff.full_name,
            "department_id": str(staff.department_id) if staff.department_id else None,
            "phone": staff.phone,
            "email": staff.email,
            "designation": staff.designation,
            "joining_date": staff.joining_date.isoformat() if staff.joining_date else None,
            "status": staff.status.value,
        }

    @staticmethod
    def _doctor_dict(doctor: Doctor) -> dict[str, object]:
        return {
            "staff_id": str(doctor.staff_id),
            "registration_no": doctor.registration_no,
            "credential_expiry": doctor.credential_expiry.isoformat(),
            "specialty": doctor.specialty,
            "qualification": doctor.qualification,
            "consultation_fee": str(doctor.consultation_fee),
            "credential_alert_days": doctor.credential_alert_days,
            "status": doctor.status.value,
        }
