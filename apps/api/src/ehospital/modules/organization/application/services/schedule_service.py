"""Schedule and leave use cases, scoped to the acting branch."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.errors import ConflictError, NotFoundError
from ehospital.modules.organization.application.services.base import AuditedService
from ehospital.modules.organization.domain.ports import LeaveRepository, ScheduleRepository
from ehospital.modules.organization.domain.schedule import DoctorLeave, ScheduleSession
from ehospital.shared.audit import AuditWriter


class ScheduleService(AuditedService):
    def __init__(
        self,
        *,
        schedules: ScheduleRepository,
        leaves: LeaveRepository,
        audit_writer: AuditWriter | None = None,
    ) -> None:
        super().__init__(audit_writer)
        self._schedules = schedules
        self._leaves = leaves

    def _scope(self, item: ScheduleSession | DoctorLeave, actor: ActingUser) -> None:
        if (
            item is None
            or item.hospital_id != actor.hospital_id
            or item.branch_id != actor.branch_id
        ):
            raise NotFoundError("Schedule or leave not found")

    def create_schedule(self, schedule: ScheduleSession, actor: ActingUser) -> ScheduleSession:
        self.require(actor, "organization:schedule_manage")
        self._scope(schedule, actor)
        if any(
            existing.overlaps(schedule)
            for existing in self._schedules.list_by_scope(
                actor.hospital_id, actor.branch_id, doctor_id=schedule.doctor_id
            )
        ):
            raise ConflictError("Doctor schedule overlaps an existing session")
        self._schedules.add(schedule)
        self.audit(actor, "schedule:create", "doctor_schedules", schedule.id)
        return schedule

    def list_schedules(
        self, actor: ActingUser, *, doctor_id: UUID | None = None
    ) -> tuple[ScheduleSession, ...]:
        self.require(actor, "organization:schedule_read")
        return tuple(
            self._schedules.list_by_scope(actor.hospital_id, actor.branch_id, doctor_id=doctor_id)
        )

    def create_leave(self, leave: DoctorLeave, actor: ActingUser) -> DoctorLeave:
        self.require(actor, "organization:schedule_manage")
        self._scope(leave, actor)
        if any(
            existing.overlaps(leave.starts_at, leave.ends_at)
            for existing in self._leaves.list_by_scope(
                actor.hospital_id,
                actor.branch_id,
                doctor_id=leave.doctor_id,
                from_at=leave.starts_at,
                to_at=leave.ends_at,
            )
        ):
            raise ConflictError("Doctor leave overlaps an existing leave")
        self._leaves.add(leave)
        self.audit(actor, "doctor_leave:create", "doctor_leaves", leave.id)
        return leave

    def availability(self, actor: ActingUser, *, doctor_id: UUID, at: datetime) -> bool:
        self.require(actor, "organization:schedule_read")
        schedules = self._schedules.list_by_scope(
            actor.hospital_id, actor.branch_id, doctor_id=doctor_id
        )
        leaves = self._leaves.list_by_scope(
            actor.hospital_id, actor.branch_id, doctor_id=doctor_id, from_at=at, to_at=at
        )
        return any(
            at in slots for schedule in schedules for slots in (schedule.slots_for(at.date()),)
        ) and not any(leave.covers(at) for leave in leaves)
