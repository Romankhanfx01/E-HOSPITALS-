"""PostgreSQL repositories for Phase 2.1 schedules and doctor leave."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.organization.domain.ports import LeaveRepository, ScheduleRepository
from ehospital.modules.organization.domain.schedule import DoctorLeave, ScheduleSession
from ehospital.shared.errors import ConflictError


class PgScheduleRepository(ScheduleRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> ScheduleSession:
        m = row._mapping
        return ScheduleSession(
            id=UUID(str(m["schedule_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            doctor_id=UUID(str(m["doctor_id"])),
            department_id=UUID(str(m["department_id"])) if m["department_id"] else UUID(int=0),
            weekday=m["weekday"],
            starts_at=m["start_time"],
            ends_at=m["end_time"],
            slot_duration_minutes=m["slot_duration_minutes"],
            maximum_patients=m["maximum_patients"],
            active=m["active"],
            version=m.get("version", 1),
            valid_from=m.get("valid_from"),
            valid_to=m.get("valid_to"),
        )

    def add(self, schedule: ScheduleSession) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.doctor_schedules (schedule_id,hospital_id,doctor_id,branch_id,department_id,weekday,start_time,end_time,slot_minutes,slot_duration_minutes,maximum_patients,active,version,valid_from,valid_to) VALUES (:id,:hospital,:doctor,:branch,:department,:weekday,:start,:end,:slot,:slot,:max,:active,:version,:valid_from,:valid_to)"  # noqa: E501
            ),
            {
                "id": schedule.id,
                "hospital": schedule.hospital_id,
                "doctor": schedule.doctor_id,
                "branch": schedule.branch_id,
                "department": schedule.department_id,
                "weekday": schedule.weekday,
                "start": schedule.starts_at,
                "end": schedule.ends_at,
                "slot": schedule.slot_duration_minutes,
                "max": schedule.maximum_patients,
                "active": schedule.active,
                "version": schedule.version,
                "valid_from": schedule.valid_from,
                "valid_to": schedule.valid_to,
            },
        )

    def get(self, schedule_id: UUID) -> ScheduleSession | None:
        row = self._session.execute(
            text(
                "SELECT schedule_id,hospital_id,doctor_id,branch_id,department_id,weekday,start_time,end_time,slot_duration_minutes,maximum_patients,active,version,valid_from,valid_to FROM ehospital.doctor_schedules WHERE schedule_id=:id"  # noqa: E501
            ),
            {"id": schedule_id},
        ).first()
        return self._to_domain(row) if row else None

    def list_by_scope(
        self,
        hospital_id: UUID,
        branch_id: UUID,
        *,
        doctor_id: UUID | None = None,
        active_only: bool = True,
    ) -> Sequence[ScheduleSession]:
        rows = self._session.execute(
            text(
                "SELECT schedule_id,hospital_id,doctor_id,branch_id,department_id,weekday,start_time,end_time,slot_duration_minutes,maximum_patients,active,version,valid_from,valid_to FROM ehospital.doctor_schedules WHERE hospital_id=:hospital AND branch_id=:branch AND (:doctor IS NULL OR doctor_id=:doctor) AND (:active=false OR active) ORDER BY doctor_id,weekday,start_time"  # noqa: E501
            ),
            {
                "hospital": hospital_id,
                "branch": branch_id,
                "doctor": doctor_id,
                "active": active_only,
            },
        ).all()
        return [self._to_domain(r) for r in rows]

    def save(self, schedule: ScheduleSession, *, expected_version: int | None = None) -> None:
        expected = schedule.version - 1 if expected_version is None else expected_version
        result = cast(
            Any,
            self._session.execute(
                text(
                    "UPDATE ehospital.doctor_schedules SET weekday=:weekday,start_time=:start_time,end_time=:end_time,slot_duration_minutes=:slot,slot_minutes=:slot,maximum_patients=:max,active=:active,version=:version,valid_from=:valid_from,valid_to=:valid_to,updated_at=now() WHERE schedule_id=:id AND hospital_id=:hospital AND version=:expected"  # noqa: E501
                ),
                {
                    "weekday": schedule.weekday,
                    "start_time": schedule.starts_at,
                    "end_time": schedule.ends_at,
                    "slot": schedule.slot_duration_minutes,
                    "max": schedule.maximum_patients,
                    "active": schedule.active,
                    "version": schedule.version,
                    "valid_from": schedule.valid_from,
                    "valid_to": schedule.valid_to,
                    "id": schedule.id,
                    "hospital": schedule.hospital_id,
                    "expected": expected,
                },
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Schedule was modified concurrently; retry")

    def delete(self, schedule_id: UUID) -> None:
        self._session.execute(
            text("DELETE FROM ehospital.doctor_schedules WHERE schedule_id=:id"),
            {"id": schedule_id},
        )


class PgLeaveRepository(LeaveRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> DoctorLeave:
        m = row._mapping
        return DoctorLeave(
            id=UUID(str(m["leave_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            doctor_id=UUID(str(m["doctor_id"])),
            starts_at=m["starts_at"],
            ends_at=m["ends_at"],
            reason=m["reason"] or "",
        )

    def add(self, leave: DoctorLeave) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.doctor_leaves (leave_id,hospital_id,branch_id,doctor_id,starts_at,ends_at,leave_date,reason,status) VALUES (:id,:hospital,:branch,:doctor,:start,:end,(:start AT TIME ZONE 'Asia/Karachi')::date,:reason,'APPROVED')"  # noqa: E501
            ),
            {
                "id": leave.id,
                "hospital": leave.hospital_id,
                "branch": leave.branch_id,
                "doctor": leave.doctor_id,
                "start": leave.starts_at,
                "end": leave.ends_at,
                "reason": leave.reason,
            },
        )

    def get(self, leave_id: UUID) -> DoctorLeave | None:
        row = self._session.execute(
            text(
                "SELECT leave_id,hospital_id,branch_id,doctor_id,starts_at,ends_at,reason FROM ehospital.doctor_leaves WHERE leave_id=:id AND status='APPROVED'"  # noqa: E501
            ),
            {"id": leave_id},
        ).first()
        return self._to_domain(row) if row else None

    def list_by_scope(
        self,
        hospital_id: UUID,
        branch_id: UUID,
        *,
        doctor_id: UUID | None = None,
        from_at: datetime | None = None,
        to_at: datetime | None = None,
    ) -> Sequence[DoctorLeave]:
        rows = self._session.execute(
            text(
                "SELECT leave_id,hospital_id,branch_id,doctor_id,starts_at,ends_at,reason FROM ehospital.doctor_leaves WHERE hospital_id=:hospital AND branch_id=:branch AND status='APPROVED' AND (:doctor IS NULL OR doctor_id=:doctor) AND (:from_at IS NULL OR ends_at>:from_at) AND (:to_at IS NULL OR starts_at<:to_at) ORDER BY starts_at"  # noqa: E501
            ),
            {
                "hospital": hospital_id,
                "branch": branch_id,
                "doctor": doctor_id,
                "from_at": from_at,
                "to_at": to_at,
            },
        ).all()
        return [self._to_domain(r) for r in rows]

    def delete(self, leave_id: UUID) -> None:
        self._session.execute(
            text(
                "UPDATE ehospital.doctor_leaves SET status='CANCELLED',version=version+1 WHERE leave_id=:id"  # noqa: E501
            ),
            {"id": leave_id},
        )
