"""PostgreSQL appointment repository."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Integer, String, bindparam, text
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.reception.domain.appointment import (
    Appointment,
    AppointmentSource,
    AppointmentStatus,
)
from ehospital.modules.reception.domain.ports import AppointmentRepository
from ehospital.shared.errors import ConflictError

_COLUMNS = (
    "appointment_id, appointment_no, hospital_id, branch_id, patient_id, doctor_id, "
    "schedule_id, scheduled_at, status, source, cancellation_reason, no_show_reason, "
    "overbooked, overbooking_reason, affected_by_leave, version"
)
_UUID = PostgreSQLUUID(as_uuid=True)
_TSTZ = DateTime(timezone=True)


class PgAppointmentRepository(AppointmentRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Appointment:
        m = row._mapping
        return Appointment(
            id=UUID(str(m["appointment_id"])),
            appointment_no=m["appointment_no"],
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            patient_id=UUID(str(m["patient_id"])),
            doctor_id=UUID(str(m["doctor_id"])) if m["doctor_id"] else None,
            schedule_id=UUID(str(m["schedule_id"])) if m["schedule_id"] else None,
            scheduled_at=m["scheduled_at"],
            status=AppointmentStatus(m["status"]),
            source=AppointmentSource(m["source"]),
            cancellation_reason=m["cancellation_reason"],
            no_show_reason=m["no_show_reason"],
            overbooked=m["overbooked"],
            overbooking_reason=m["overbooking_reason"],
            affected_by_leave=m["affected_by_leave"],
            version=m["version"],
        )

    def add(self, a: Appointment) -> None:
        statement = text(
            "INSERT INTO ehospital.appointments ("
            "appointment_id, appointment_no, hospital_id, branch_id, patient_id, doctor_id, "
            "schedule_id, appointment_at, scheduled_at, status, source, cancellation_reason, "
            "no_show_reason, overbooked, overbooking_reason, affected_by_leave, version) "
            "VALUES (:id,:no,:hospital,:branch,:patient,:doctor,:schedule,:at,:at,:status,"
            ":source,:cancel,:noshow,:overbooked,:overreason,:leave,:version)"
        ).bindparams(
            bindparam("id", type_=_UUID),
            bindparam("no", type_=String(40)),
            bindparam("hospital", type_=_UUID),
            bindparam("branch", type_=_UUID),
            bindparam("patient", type_=_UUID),
            bindparam("doctor", type_=_UUID),
            bindparam("schedule", type_=_UUID),
            bindparam("at", type_=_TSTZ),
            bindparam("status", type_=String(20)),
            bindparam("source", type_=String(20)),
            bindparam("cancel", type_=String(300)),
            bindparam("noshow", type_=String(300)),
            bindparam("overbooked", type_=Boolean),
            bindparam("overreason", type_=String(300)),
            bindparam("leave", type_=Boolean),
            bindparam("version", type_=Integer),
        )
        self._session.execute(
            statement,
            {
                "id": a.id,
                "no": a.appointment_no,
                "hospital": a.hospital_id,
                "branch": a.branch_id,
                "patient": a.patient_id,
                "doctor": a.doctor_id,
                "schedule": a.schedule_id,
                "at": a.scheduled_at,
                "status": a.status.value,
                "source": a.source.value,
                "cancel": a.cancellation_reason,
                "noshow": a.no_show_reason,
                "overbooked": a.overbooked,
                "overreason": a.overbooking_reason,
                "leave": a.affected_by_leave,
                "version": a.version,
            },
        )

    def get(self, appointment_id: UUID) -> Appointment | None:
        statement = text(
            f"SELECT {_COLUMNS} FROM ehospital.appointments WHERE appointment_id=:id"  # nosec B608 - static column list; bound params
        ).bindparams(bindparam("id", type_=_UUID))
        row = self._session.execute(statement, {"id": appointment_id}).first()
        return self._to_domain(row) if row else None

    def get_by_number(self, hospital_id: UUID, appointment_no: str) -> Appointment | None:
        statement = text(
            f"SELECT {_COLUMNS} FROM ehospital.appointments "  # nosec B608 - static column list; bound params
            "WHERE hospital_id=:hospital AND appointment_no=:no"
        ).bindparams(bindparam("hospital", type_=_UUID), bindparam("no", type_=String(40)))
        row = self._session.execute(
            statement, {"hospital": hospital_id, "no": appointment_no}
        ).first()
        return self._to_domain(row) if row else None

    def list_by_scope(
        self,
        hospital_id: UUID,
        branch_id: UUID,
        *,
        from_at: datetime | None = None,
        to_at: datetime | None = None,
    ) -> Sequence[Appointment]:
        statement = text(
            f"SELECT {_COLUMNS} FROM ehospital.appointments "  # nosec B608 - static column list; bound params
            "WHERE hospital_id=:hospital AND branch_id=:branch "
            "AND (:from_at IS NULL OR scheduled_at>=:from_at) "
            "AND (:to_at IS NULL OR scheduled_at<:to_at) "
            "ORDER BY scheduled_at, appointment_no"
        ).bindparams(
            bindparam("hospital", type_=_UUID),
            bindparam("branch", type_=_UUID),
            bindparam("from_at", type_=_TSTZ),
            bindparam("to_at", type_=_TSTZ),
        )
        rows = self._session.execute(
            statement,
            {"hospital": hospital_id, "branch": branch_id, "from_at": from_at, "to_at": to_at},
        ).all()
        return [self._to_domain(row) for row in rows]

    def save(self, a: Appointment, *, expected_version: int) -> None:
        statement = text(
            "UPDATE ehospital.appointments SET status=:status, schedule_id=:schedule, "
            "scheduled_at=:scheduled_at, appointment_at=:scheduled_at, "
            "cancellation_reason=:cancel, no_show_reason=:noshow, "
            "affected_by_leave=:leave, version=:version, updated_at=now() "
            "WHERE appointment_id=:id AND hospital_id=:hospital AND version=:expected"
        ).bindparams(
            bindparam("status", type_=String(20)),
            bindparam("schedule", type_=_UUID),
            bindparam("scheduled_at", type_=_TSTZ),
            bindparam("cancel", type_=String(300)),
            bindparam("noshow", type_=String(300)),
            bindparam("leave", type_=Boolean),
            bindparam("version", type_=Integer),
            bindparam("id", type_=_UUID),
            bindparam("hospital", type_=_UUID),
            bindparam("expected", type_=Integer),
        )
        result = cast(
            Any,
            self._session.execute(
                statement,
                {
                    "status": a.status.value,
                    "schedule": a.schedule_id,
                    "scheduled_at": a.scheduled_at,
                    "cancel": a.cancellation_reason,
                    "noshow": a.no_show_reason,
                    "leave": a.affected_by_leave,
                    "version": a.version,
                    "id": a.id,
                    "hospital": a.hospital_id,
                    "expected": expected_version,
                },
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Appointment was modified concurrently; retry")
