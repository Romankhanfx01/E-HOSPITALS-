"""Focused HTTP contract tests for Phase 2.1 appointment endpoints."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from ehospital.main import create_app
from ehospital.modules.identity.api.dependencies import (
    CurrentUser,
    get_audit_writer,
    get_current_user,
    get_db,
)
from ehospital.modules.reception.api.dependencies import get_appointment_service
from ehospital.modules.reception.domain.appointment import Appointment


class FakeSession:
    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass

    def close(self) -> None:
        pass


class FakeAppointments:
    def __init__(self) -> None:
        self.patient_id = uuid4()
        self.doctor_id = uuid4()
        self.appointment = Appointment.book(
            appointment_no="A-001",
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            patient_id=self.patient_id,
            doctor_id=self.doctor_id,
            schedule_id=None,
            scheduled_at=datetime(2026, 12, 21, 9, tzinfo=UTC),
        )

    def book(self, command, actor):
        return self.appointment

    def list(self, *args, **kwargs):
        return [self.appointment]

    def cancel(self, command, actor):
        self.appointment = self.appointment.cancel(command.reason)
        return self.appointment

    def no_show(self, command, actor):
        self.appointment = self.appointment.mark_no_show(command.reason)
        return self.appointment

    def reschedule(self, command, actor):
        self.appointment = Appointment(
            **{
                **{
                    field: getattr(self.appointment, field)
                    for field in self.appointment.__dataclass_fields__
                },
                "schedule_id": command.schedule_id,
                "scheduled_at": command.scheduled_at,
                "version": self.appointment.version + 1,
            }
        )
        return self.appointment


HOSPITAL = uuid4()
BRANCH = uuid4()
USER = uuid4()


def make_client() -> tuple[TestClient, FakeAppointments]:
    app = create_app()
    fake = FakeAppointments()
    current = CurrentUser(
        USER,
        uuid4(),
        HOSPITAL,
        BRANCH,
        ["receptionist"],
        frozenset({"reception:appointment_manage"}),
    )
    app.dependency_overrides[get_current_user] = lambda: current
    app.dependency_overrides[get_appointment_service] = lambda: fake
    app.dependency_overrides[get_audit_writer] = lambda: object()
    app.dependency_overrides[get_db] = lambda: iter((FakeSession(),))
    return TestClient(app), fake


def test_appointment_routes_are_wired_and_return_safe_shapes() -> None:
    client, fake = make_client()
    created = client.post(
        "/api/v1/reception/appointments",
        json={
            "branch_id": str(BRANCH),
            "patient_id": str(fake.patient_id),
            "doctor_id": str(fake.doctor_id),
            "scheduled_at": "2026-12-21T09:00:00Z",
            "appointment_no": "A-001",
        },
    )
    assert created.status_code == 201, created.text
    assert set(created.json()) >= {"id", "appointment_no", "status", "scheduled_at", "version"}

    listed = client.get("/api/v1/reception/appointments")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1


def test_cancel_no_show_and_reschedule_use_reasoned_commands() -> None:
    client, fake = make_client()
    appointment_id = str(fake.appointment.id)
    cancelled = client.post(
        f"/api/v1/reception/appointments/{appointment_id}/cancel",
        json={"reason": "Patient requested"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    # A new world is used because a cancelled appointment cannot be no-showed/rescheduled.
    client, fake = make_client()
    appointment_id = str(fake.appointment.id)
    no_show = client.post(
        f"/api/v1/reception/appointments/{appointment_id}/no-show",
        json={"reason": "Did not attend"},
    )
    assert no_show.status_code == 200
    assert no_show.json()["status"] == "NO_SHOW"

    client, fake = make_client()
    response = client.post(
        f"/api/v1/reception/appointments/{fake.appointment.id}/reschedule",
        json={
            "scheduled_at": (
                datetime(2026, 12, 21, 10, tzinfo=UTC) + timedelta(minutes=15)
            ).isoformat(),
            "reason": "Doctor availability changed",
        },
    )
    assert response.status_code == 200
    assert response.json()["version"] == 2
