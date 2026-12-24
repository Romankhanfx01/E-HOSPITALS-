from datetime import UTC, datetime
from uuid import uuid4

import pytest

from ehospital.modules.reception.domain.appointment import Appointment, AppointmentStatus


def make():
    return Appointment.book(
        appointment_no="A-1",
        hospital_id=uuid4(),
        branch_id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        schedule_id=None,
        scheduled_at=datetime(2026, 12, 21, 9, tzinfo=UTC),
    )


def test_booking_requires_timezone_aware_time():
    with pytest.raises(ValueError, match="timezone"):
        Appointment.book(
            appointment_no="A",
            hospital_id=uuid4(),
            branch_id=uuid4(),
            patient_id=uuid4(),
            doctor_id=uuid4(),
            schedule_id=None,
            scheduled_at=datetime(2026, 1, 1, 9),
        )


def test_cancel_requires_reason_and_preserves_record():
    appointment = make().cancel("Patient requested")
    assert appointment.status == AppointmentStatus.CANCELLED
    assert appointment.cancellation_reason == "Patient requested"
    assert appointment.id


def test_overbook_requires_reason():
    with pytest.raises(ValueError, match="overbooking"):
        Appointment.book(
            appointment_no="A",
            hospital_id=uuid4(),
            branch_id=uuid4(),
            patient_id=uuid4(),
            doctor_id=uuid4(),
            schedule_id=None,
            scheduled_at=datetime(2026, 1, 1, 9, tzinfo=UTC),
            overbooked=True,
        )
