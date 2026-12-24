"""Pure scheduling rules for OPD sub-phase 2.1.

This module deliberately has no framework or persistence imports. Database-backed
availability and capacity checks belong to the application/infrastructure layers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class ScheduleSession:
    """A recurring weekly doctor session within one branch and department."""

    id: UUID
    hospital_id: UUID
    branch_id: UUID
    doctor_id: UUID
    department_id: UUID
    weekday: int
    starts_at: time
    ends_at: time
    slot_duration_minutes: int
    maximum_patients: int
    active: bool = True
    version: int = 1
    valid_from: date | None = None
    valid_to: date | None = None

    def __post_init__(self) -> None:
        if not 0 <= self.weekday <= 6:
            raise ValueError("weekday must be between 0 and 6")
        if self.starts_at >= self.ends_at:
            raise ValueError("schedule start must be before schedule end")
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_from > self.valid_to
        ):
            raise ValueError("valid_from must be on or before valid_to")

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        doctor_id: UUID,
        department_id: UUID,
        weekday: int,
        starts_at: time,
        ends_at: time,
        slot_duration_minutes: int,
        maximum_patients: int,
    ) -> ScheduleSession:
        if not 0 <= weekday <= 6:
            raise ValueError("weekday must be between 0 and 6")
        if starts_at >= ends_at:
            raise ValueError("schedule start must be before schedule end")
        if slot_duration_minutes <= 0:
            raise ValueError("slot duration must be positive")
        duration = (
            datetime.combine(date.min, ends_at) - datetime.combine(date.min, starts_at)
        ).seconds // 60
        if slot_duration_minutes > duration:
            raise ValueError("slot duration cannot exceed session duration")
        if maximum_patients <= 0:
            raise ValueError("maximum patients must be positive")
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            branch_id=branch_id,
            doctor_id=doctor_id,
            department_id=department_id,
            weekday=weekday,
            starts_at=starts_at,
            ends_at=ends_at,
            slot_duration_minutes=slot_duration_minutes,
            maximum_patients=maximum_patients,
        )

    def slots_for(self, day: date) -> tuple[datetime, ...]:
        """Return deterministic slot starts for a matching calendar day."""
        if not self.active or day.weekday() != self.weekday:
            return ()
        if self.valid_from is not None and day < self.valid_from:
            return ()
        if self.valid_to is not None and day > self.valid_to:
            return ()
        current = datetime.combine(day, self.starts_at)
        end = datetime.combine(day, self.ends_at)
        slots: list[datetime] = []
        while current + timedelta(minutes=self.slot_duration_minutes) <= end:
            slots.append(current)
            current += timedelta(minutes=self.slot_duration_minutes)
        return tuple(slots)

    def overlaps(self, other: ScheduleSession) -> bool:
        """Return whether active sessions overlap for the same doctor context."""
        if not self.active or not other.active:
            return False
        if (
            self.hospital_id != other.hospital_id
            or self.branch_id != other.branch_id
            or self.doctor_id != other.doctor_id
            or self.department_id != other.department_id
            or self.weekday != other.weekday
        ):
            return False
        return self.starts_at < other.ends_at and other.starts_at < self.ends_at


@dataclass(frozen=True, slots=True)
class DoctorLeave:
    """An approved interval that blocks newly booked appointments."""

    id: UUID
    hospital_id: UUID
    branch_id: UUID
    doctor_id: UUID
    starts_at: datetime
    ends_at: datetime
    reason: str

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        doctor_id: UUID,
        starts_at: datetime,
        ends_at: datetime,
        reason: str,
    ) -> DoctorLeave:
        if starts_at.tzinfo is None or ends_at.tzinfo is None:
            raise ValueError("leave timestamps must be timezone-aware")
        if starts_at >= ends_at:
            raise ValueError("leave start must be before leave end")
        clean_reason = reason.strip()
        if not clean_reason:
            raise ValueError("leave reason is required")
        return cls(uuid4(), hospital_id, branch_id, doctor_id, starts_at, ends_at, clean_reason)

    def covers(self, appointment_at: datetime) -> bool:
        return self.starts_at <= appointment_at < self.ends_at

    def overlaps(self, starts_at: datetime, ends_at: datetime) -> bool:
        return self.starts_at < ends_at and starts_at < self.ends_at
