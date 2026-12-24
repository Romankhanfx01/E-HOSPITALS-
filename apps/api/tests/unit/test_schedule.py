from datetime import UTC, date, datetime, time
from uuid import uuid4

import pytest

from ehospital.modules.organization.domain.schedule import DoctorLeave, ScheduleSession


def ids():
    return uuid4(), uuid4(), uuid4(), uuid4()


def test_schedule_rejects_invalid_interval():
    hospital, branch, doctor, department = ids()
    with pytest.raises(ValueError, match="before"):
        ScheduleSession.create(
            hospital_id=hospital,
            branch_id=branch,
            doctor_id=doctor,
            department_id=department,
            weekday=1,
            starts_at=time(10),
            ends_at=time(10),
            slot_duration_minutes=15,
            maximum_patients=4,
        )


def test_schedule_generates_slots_for_matching_weekday():
    hospital, branch, doctor, department = ids()
    schedule = ScheduleSession.create(
        hospital_id=hospital,
        branch_id=branch,
        doctor_id=doctor,
        department_id=department,
        weekday=0,
        starts_at=time(9),
        ends_at=time(10),
        slot_duration_minutes=20,
        maximum_patients=3,
    )
    assert schedule.slots_for(date(2026, 12, 21)) == (
        datetime(2026, 12, 21, 9),
        datetime(2026, 12, 21, 9, 20),
        datetime(2026, 12, 21, 9, 40),
    )
    assert schedule.slots_for(date(2026, 12, 22)) == ()


def test_leave_requires_timezone_aware_interval_and_covers_start():
    hospital, branch, doctor, _ = ids()
    leave = DoctorLeave.create(
        hospital_id=hospital,
        branch_id=branch,
        doctor_id=doctor,
        starts_at=datetime(2026, 12, 21, 9, tzinfo=UTC),
        ends_at=datetime(2026, 12, 21, 17, tzinfo=UTC),
        reason="Annual leave",
    )
    assert leave.covers(datetime(2026, 12, 21, 9, tzinfo=UTC))
    assert not leave.covers(datetime(2026, 12, 21, 17, tzinfo=UTC))
