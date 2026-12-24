"""PostgreSQL integration/security tests for Phase 2.1 appointments."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.errors import ConflictError, NotFoundError
from ehospital.modules.patient.domain.value_objects import MRN
from ehospital.modules.patient.infrastructure.patient_repository import PgPatientRepository
from ehospital.modules.reception.application.commands import (
    BookAppointmentCommand,
    CancelAppointmentCommand,
)
from ehospital.modules.reception.application.service import AppointmentService
from ehospital.modules.reception.domain.appointment import Appointment, AppointmentStatus
from ehospital.modules.reception.infrastructure.appointment_repository import (
    PgAppointmentRepository,
)
from ehospital.shared.audit_store import PgAuditWriter

pytestmark = pytest.mark.integration


class DbPatientLookup:
    """Small adapter backed by the real patient repository for service tests."""

    def __init__(self, repo: PgPatientRepository) -> None:
        self.repo = repo

    def get(self, actor: ActingUser, patient_id: UUID):
        patient = self.repo.get(patient_id)
        if (
            patient is None
            or patient.hospital_id != actor.hospital_id
            or patient.branch_id != actor.branch_id
        ):
            raise NotFoundError("Patient not found")
        return patient


def _actor(user_id: UUID, hospital_id: UUID, branch_id: UUID) -> ActingUser:
    return ActingUser(
        user_id=user_id,
        hospital_id=hospital_id,
        branch_id=branch_id,
        roles=frozenset({"hospital_admin"}),
        permissions=frozenset({"reception:appointment_manage", "patient:read"}),
        correlation_id=str(uuid4()),
    )


@pytest.fixture()
def pg_case():
    url = os.environ.get("DATABASE_URL") or os.environ.get("EHOSPITAL_DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL is required for PostgreSQL integration tests")
    engine = create_engine(url)
    hospital_id, branch_id, other_branch_id = uuid4(), uuid4(), uuid4()
    user_id, other_user_id = uuid4(), uuid4()
    patient_id, doctor_id, staff_id = uuid4(), uuid4(), uuid4()
    connected = False
    try:
        with engine.begin() as connection:
            connected = True
            connection.execute(
                text(
                    "INSERT INTO ehospital.hospitals (hospital_id, code, name) VALUES (:id, :code, 'Integration Hospital')"  # noqa: E501
                ),
                {"id": hospital_id, "code": f"T{str(hospital_id)[:7]}"},
            )
            connection.execute(
                text(
                    "INSERT INTO ehospital.branches (branch_id, hospital_id, code, name) VALUES (:id, :hospital, 'MAIN', 'Main')"  # noqa: E501
                ),
                {"id": branch_id, "hospital": hospital_id},
            )
            connection.execute(
                text(
                    "INSERT INTO ehospital.branches (branch_id, hospital_id, code, name) VALUES (:id, :hospital, 'OTHER', 'Other')"  # noqa: E501
                ),
                {"id": other_branch_id, "hospital": hospital_id},
            )
            for uid in (user_id, other_user_id):
                connection.execute(
                    text(
                        "INSERT INTO ehospital.users (user_id, hospital_id, username, password_hash) VALUES (:id, :hospital, :username, 'test')"  # noqa: E501
                    ),
                    {"id": uid, "hospital": hospital_id, "username": f"u-{uid}"},
                )
            connection.execute(
                text(
                    "INSERT INTO ehospital.staff (staff_id, hospital_id, user_id, full_name) VALUES (:id, :hospital, :user, 'Integration Doctor')"  # noqa: E501
                ),
                {"id": staff_id, "hospital": hospital_id, "user": user_id},
            )
            connection.execute(
                text("INSERT INTO ehospital.doctors (doctor_id, staff_id) VALUES (:id, :staff)"),
                {"id": doctor_id, "staff": staff_id},
            )
            connection.execute(
                text(
                    "INSERT INTO ehospital.patients\n"
                    "  (patient_id, hospital_id, branch_id, mrn, status, full_name, "
                    "gender, date_of_birth, version)\n"
                    "VALUES (:id, :hospital, :branch, :mrn, 'ACTIVE', "
                    "'Integration Patient', 'U', '1990-01-01', 1)"
                ),
                {
                    "id": patient_id,
                    "hospital": hospital_id,
                    "branch": branch_id,
                    "mrn": MRN.format(f"T{str(hospital_id)[:3].upper()}", 2026, 1).value,
                },
            )
            required = connection.execute(
                text("""SELECT count(*) FROM information_schema.columns
                WHERE table_schema='ehospital' AND table_name='appointments'
                AND column_name IN ('appointment_no', 'scheduled_at', 'no_show_reason', 'version')""")  # noqa: E501
            ).scalar_one()
            if required != 4:
                pytest.skip("Phase 2.1 appointment migration is not applied")
        yield {
            "engine": engine,
            "hospital": hospital_id,
            "branch": branch_id,
            "other_branch": other_branch_id,
            "user": user_id,
            "other_user": other_user_id,
            "patient": patient_id,
            "doctor": doctor_id,
        }
    except OperationalError as exc:
        if not connected:
            pytest.skip(f"PostgreSQL integration database is unavailable: {exc}")
        raise
    finally:
        if not connected:
            engine.dispose()
        else:
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM ehospital.appointments WHERE hospital_id=CAST(:id AS uuid)"),
                    {"id": hospital_id},
                )
                connection.execute(
                    text("DELETE FROM ehospital.patients WHERE patient_id=CAST(:id AS uuid)"),
                    {"id": patient_id},
                )
                connection.execute(
                    text("DELETE FROM ehospital.doctors WHERE doctor_id=CAST(:id AS uuid)"),
                    {"id": doctor_id},
                )
                connection.execute(
                    text("DELETE FROM ehospital.staff WHERE staff_id=CAST(:id AS uuid)"),
                    {"id": staff_id},
                )
                # Fixture cleanup must use the database owner to remove synthetic audit
                # rows; production connections cannot bypass the append-only trigger.
                connection.execute(text("ALTER TABLE ehospital.audit_logs DISABLE TRIGGER USER"))
                try:
                    connection.execute(
                        text(
                            "DELETE FROM ehospital.audit_logs WHERE hospital_id=CAST(:id AS uuid)"
                        ),
                        {"id": hospital_id},
                    )
                finally:
                    connection.execute(text("ALTER TABLE ehospital.audit_logs ENABLE TRIGGER USER"))
                connection.execute(
                    text(
                        "DELETE FROM ehospital.users WHERE user_id IN "
                        "(CAST(:one AS uuid), CAST(:two AS uuid))"
                    ),
                    {"one": user_id, "two": other_user_id},
                )
                connection.execute(
                    text("DELETE FROM ehospital.branches WHERE hospital_id=CAST(:id AS uuid)"),
                    {"id": hospital_id},
                )
                connection.execute(
                    text("DELETE FROM ehospital.hospitals WHERE hospital_id=CAST(:id AS uuid)"),
                    {"id": hospital_id},
                )
        engine.dispose()


def _book(case, *, branch_id=None, number="A-001") -> Appointment:
    return Appointment.book(
        appointment_no=number,
        hospital_id=case["hospital"],
        branch_id=branch_id or case["branch"],
        patient_id=case["patient"],
        doctor_id=case["doctor"],
        schedule_id=None,
        scheduled_at=datetime(2026, 12, 21, 9, tzinfo=UTC),
    )


def test_repository_round_trip_scopes_by_branch_and_preserves_no_show_reason(pg_case):
    with Session(pg_case["engine"]) as session:
        repo = PgAppointmentRepository(session)
        appointment = _book(pg_case)
        repo.add(appointment)
        session.commit()
        assert [row.id for row in repo.list_by_scope(pg_case["hospital"], pg_case["branch"])] == [
            appointment.id
        ]
        assert repo.list_by_scope(pg_case["hospital"], pg_case["other_branch"]) == []
        no_show = appointment.mark_no_show("No answer after three calls")
        repo.save(no_show, expected_version=appointment.version)
        session.commit()
        stored = repo.get(appointment.id)
        assert stored is not None
        assert stored.status is AppointmentStatus.NO_SHOW
        assert stored.no_show_reason == "No answer after three calls"
        assert stored.version == 2


def test_repository_rejects_stale_optimistic_lock(pg_case):
    with Session(pg_case["engine"]) as session:
        repo = PgAppointmentRepository(session)
        appointment = _book(pg_case)
        repo.add(appointment)
        session.commit()
        first = repo.get(appointment.id)
        second = repo.get(appointment.id)
        assert first is not None and second is not None
        repo.save(first.cancel("First operator cancelled"), expected_version=first.version)
        session.commit()
        with pytest.raises(ConflictError, match="modified concurrently"):
            repo.save(second.cancel("Stale operator cancelled"), expected_version=second.version)


def test_service_rejects_deceased_patient_before_insert(pg_case):
    with Session(pg_case["engine"]) as session:
        session.execute(
            text(
                "UPDATE ehospital.patients SET status='DECEASED', deceased_at=now() WHERE patient_id=:id"  # noqa: E501
            ),
            {"id": pg_case["patient"]},
        )
        patient_repo = PgPatientRepository(session)
        service = AppointmentService(
            appointments=PgAppointmentRepository(session),
            patients=DbPatientLookup(patient_repo),
            audit_writer=PgAuditWriter(session),
        )
        actor = _actor(pg_case["user"], pg_case["hospital"], pg_case["branch"])
        with pytest.raises(ValueError, match="Deceased"):
            service.book(
                BookAppointmentCommand(
                    branch_id=pg_case["branch"],
                    patient_id=pg_case["patient"],
                    doctor_id=pg_case["doctor"],
                    scheduled_at=datetime(2026, 12, 21, 9, tzinfo=UTC),
                    appointment_no="DECEASED-001",
                ),
                actor,
            )
        assert (
            session.execute(
                text(
                    "SELECT count(*) FROM ehospital.appointments WHERE appointment_no='DECEASED-001'"  # noqa: E501
                )
            ).scalar_one()
            == 0
        )


def test_service_cancellation_is_branch_scoped_and_audited(pg_case):
    with Session(pg_case["engine"]) as session:
        repo = PgAppointmentRepository(session)
        appointment = _book(pg_case)
        repo.add(appointment)
        session.commit()
        service = AppointmentService(
            appointments=repo,
            patients=DbPatientLookup(PgPatientRepository(session)),
            audit_writer=PgAuditWriter(session),
        )
        outsider = _actor(pg_case["other_user"], pg_case["hospital"], pg_case["other_branch"])
        with pytest.raises(NotFoundError, match="Appointment not found"):
            service.cancel(
                CancelAppointmentCommand(appointment_id=appointment.id, reason="IDOR attempt"),
                outsider,
            )
        assert repo.get(appointment.id).status is AppointmentStatus.BOOKED
        actor = _actor(pg_case["user"], pg_case["hospital"], pg_case["branch"])
        with pytest.raises(ValueError, match="cancellation reason"):
            service.cancel(
                CancelAppointmentCommand(appointment_id=appointment.id, reason="   "), actor
            )
        updated = service.cancel(
            CancelAppointmentCommand(appointment_id=appointment.id, reason="Patient requested"),
            actor,
        )
        session.commit()
        assert updated.status is AppointmentStatus.CANCELLED
        audit = session.execute(
            text(
                "SELECT action, reason, before_data->>'status', after_data->>'status', branch_id FROM ehospital.audit_logs WHERE entity_id=:id ORDER BY audit_id DESC LIMIT 1"  # noqa: E501
            ),
            {"id": appointment.id},
        ).one()
        assert audit[0] == "appointment:cancel"
        assert audit[1] == "Patient requested"
        assert audit[2:] == ("BOOKED", "CANCELLED", pg_case["branch"])
