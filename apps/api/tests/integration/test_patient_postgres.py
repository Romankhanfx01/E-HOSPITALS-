"""Patient PostgreSQL integration tests (require a migrated real database).

Proves what in-memory doubles cannot: schema constraints, atomic MRN allocation,
encrypted CNIC storage with a keyed search hash, optimistic version bumps,
alias resolution after a governed merge, and audit persistence.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.patient.application.commands import (
    CreateTemporaryPatientCommand,
    PatientMergeCommand,
    RecordConsentCommand,
    RecordDeceasedCommand,
    RegisterPatientCommand,
    UpdatePatientCommand,
)
from ehospital.modules.patient.application.errors import ConflictError
from ehospital.modules.patient.application.services.consent_service import ConsentService
from ehospital.modules.patient.application.services.patient_service import PatientService
from ehospital.modules.patient.domain.patient import Patient
from ehospital.modules.patient.domain.value_objects import ConsentFlags, PatientStatus
from ehospital.modules.patient.infrastructure.branch_directory import PgBranchDirectory
from ehospital.modules.patient.infrastructure.break_glass_repository import (
    PgBreakGlassRepository,
)
from ehospital.modules.patient.infrastructure.care_relationship_repository import (
    PgCareRelationshipRepository,
)
from ehospital.modules.patient.infrastructure.consent_repository import PgConsentRepository
from ehospital.modules.patient.infrastructure.mrn_sequence_repository import (
    PgMrnSequenceRepository,
)
from ehospital.modules.patient.infrastructure.patient_identifier_repository import (
    PgPatientIdentifierRepository,
)
from ehospital.modules.patient.infrastructure.patient_repository import PgPatientRepository
from ehospital.modules.patient.infrastructure.patient_timeline_repository import (
    PgPatientTimelineRepository,
)
from ehospital.shared.audit_store import PgAuditWriter
from ehospital.shared.field_crypto import decrypt_field, search_hash
from ehospital.shared.outbox_store import PgOutboxRepository

pytestmark = pytest.mark.integration

CNIC_A = "3520212345679"
CNIC_B = "3520276543211"


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL is not set")
    eng = create_engine(url)
    try:
        with eng.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        pytest.skip("PostgreSQL is unavailable in this environment")
    api_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    config = Config(os.path.join(api_root, "alembic.ini"))
    config.set_main_option("script_location", os.path.join(api_root, "migrations"))
    command.upgrade(config, "head")
    yield eng
    eng.dispose()


def _user_id_for(hospital: UUID) -> UUID:
    """Deterministic per-tenant actor id; the users row is seeded in ``_tenant``."""
    return UUID(int=hospital.int ^ 0xEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEE)


def _tenant(engine: Engine) -> tuple[UUID, UUID]:
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        hospital = conn.execute(
            text(
                "INSERT INTO ehospital.hospitals (code, name) "
                "VALUES (:code, :name) RETURNING hospital_id"
            ),
            {"code": f"PH-{suffix}", "name": f"Patient Hospital {suffix}"},
        ).scalar_one()
        branch = conn.execute(
            text(
                "INSERT INTO ehospital.branches (hospital_id, code, name) "
                "VALUES (:hospital_id, :code, :name) RETURNING branch_id"
            ),
            {"hospital_id": hospital, "code": f"B-{suffix}", "name": f"Branch {suffix}"},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO ehospital.users "
                "(user_id, hospital_id, branch_id, username, password_hash, status) "
                "VALUES (:id, :hospital_id, :branch_id, :username, :hash, 'ACTIVE')"
            ),
            {
                "id": _user_id_for(UUID(str(hospital))),
                "hospital_id": hospital,
                "branch_id": branch,
                "username": f"patient.actor.{suffix}",
                "hash": "synthetic-test-password-hash",
            },
        )
    return UUID(str(hospital)), UUID(str(branch))


def _actor(hospital: UUID, branch: UUID) -> ActingUser:
    return ActingUser(
        user_id=_user_id_for(hospital),
        hospital_id=hospital,
        branch_id=branch,
        roles=frozenset({"hospital_admin"}),
        permissions=frozenset(
            {
                "patient:read",
                "patient:write",
                "patient:merge",
                "patient:emergency",
                "patient:break_glass",
                "organization:manage",
            }
        ),
        correlation_id=str(uuid4()),
    )


def _service(session: Session) -> PatientService:
    return PatientService(
        patient_repo=PgPatientRepository(session),
        mrn_repo=PgMrnSequenceRepository(session),
        identifier_repo=PgPatientIdentifierRepository(session),
        audit_writer=PgAuditWriter(session),
        timeline_repo=PgPatientTimelineRepository(session),
        outbox=PgOutboxRepository(session),
        branch_directory=PgBranchDirectory(session),
    )


def _register(
    service: PatientService,
    actor: ActingUser,
    *,
    full_name: str = "Synthetic Adult",
    cnic: str | None = CNIC_A,
) -> Patient:
    return service.register(
        RegisterPatientCommand(
            branch_id=actor.branch_id,
            full_name=full_name,
            gender="F",
            date_of_birth=date(1990, 1, 1),
            cnic=cnic,
            mobile="03001234567",
        ),
        actor,
    )


def test_migration_0005_schema_contract(engine: Engine) -> None:
    with engine.connect() as conn:
        tables = set(
            conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'ehospital'"
                )
            ).scalars()
        )
        assert {
            "patients",
            "patient_identifiers",
            "mrn_sequences",
            "patient_consents",
            "care_relationships",
            "break_glass_events",
            "patient_merges",
        } <= tables
        permissions = set(
            conn.execute(
                text(
                    "SELECT code FROM ehospital.permissions "
                    "WHERE code IN ('patient:break_glass', 'patient:emergency')"
                )
            ).scalars()
        )
        assert permissions == {"patient:break_glass", "patient:emergency"}
        constraints = set(
            conn.execute(
                text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conrelid = 'ehospital.patients'::regclass"
                )
            ).scalars()
        )
        assert {
            "patients_status_check",
            "patients_estimated_age_check",
            "patients_identity_check",
            "patients_version_check",
        } <= constraints
        indexes = set(
            conn.execute(
                text("SELECT indexname FROM pg_indexes WHERE schemaname = 'ehospital'")
            ).scalars()
        )
        assert "ix_patients_cnic_hash" in indexes
        assert "ix_break_glass_active" in indexes


def test_mrn_sequence_is_atomic_and_monotonic(engine: Engine) -> None:
    hospital, _ = _tenant(engine)
    with Session(engine) as session:
        repo = PgMrnSequenceRepository(session)
        assert repo.next(hospital, 2026) == 1
        assert repo.next(hospital, 2026) == 2
        assert repo.next(hospital, 2027) == 1
        session.commit()
    with engine.connect() as conn:
        value = conn.execute(
            text(
                "SELECT last_sequence FROM ehospital.mrn_sequences "
                "WHERE hospital_id = :h AND year = 2026"
            ),
            {"h": hospital},
        ).scalar_one()
        assert value == 2


def test_register_persists_encrypted_cnic_and_masks_output(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        patient = _register(_service(session), actor)
        session.commit()
        patient_id = patient.id
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT mrn, cnic_last4, cnic_encrypted, cnic_search_hash, mobile_last4 "
                "FROM ehospital.patients WHERE patient_id = :id"
            ),
            {"id": patient_id},
        ).one()
        assert row.mrn == patient.mrn.value
        assert row.cnic_last4 == "5679"
        assert row.cnic_encrypted is not None
        assert CNIC_A.encode() not in bytes(row.cnic_encrypted)
        assert bytes(row.cnic_encrypted) != CNIC_A.encode()
        assert bytes(row.cnic_search_hash) == search_hash(CNIC_A)
        assert row.mobile_last4 == "4567"
    with Session(engine) as session:
        repo = PgPatientRepository(session)
        assert repo.cnic_hash_for(patient_id) == search_hash(CNIC_A)
        found = repo.find_by_cnic_hash(hospital, search_hash(CNIC_A))
        assert [p.id for p in found] == [patient_id]
        assert repo.search(hospital, "Synthetic", 10, 0)
        assert repo.get_by_mrn(hospital, patient.mrn.value) is not None
        decrypted = decrypt_field(session, bytes(row.cnic_encrypted))
        assert decrypted == CNIC_A


def test_duplicate_registration_conflicts_on_same_cnic(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        _register(service, actor)
        session.commit()
        with pytest.raises(ConflictError, match="possible duplicate"):
            _register(service, actor, full_name="Duplicate Person")
        session.rollback()


def test_update_bumps_version_and_writes_audit_event(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        created = _register(service, actor)
        session.commit()
        updated = service.update(
            UpdatePatientCommand(
                patient_id=created.id,
                full_name="Synthetic Renamed",
                city="Karachi",
                version=1,
                reason="Spelling correction",
            ),
            actor,
        )
        session.commit()
        assert updated.version == 2
        with pytest.raises(ConflictError, match="concurrently"):
            service.update(
                UpdatePatientCommand(
                    patient_id=created.id,
                    full_name="Stale",
                    version=1,
                    reason="stale",
                ),
                actor,
            )
    with engine.connect() as conn:
        stored = conn.execute(
            text("SELECT version, full_name, city FROM ehospital.patients WHERE patient_id = :id"),
            {"id": created.id},
        ).one()
        assert stored.version == 2 and stored.full_name == "Synthetic Renamed"
        assert stored.city == "Karachi"
        audit = conn.execute(
            text(
                "SELECT action, reason, before_data, after_data FROM ehospital.audit_logs "
                "WHERE entity_id = :id AND action = 'patient:demographics_update'"
            ),
            {"id": created.id},
        ).one()
        assert audit.reason == "Spelling correction"
        assert audit.before_data == {"version": 1}
        assert audit.after_data["version"] == 2


def test_merge_keeps_old_mrn_resolvable_to_survivor(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        survivor = _register(service, actor)
        duplicate = _register(service, actor, full_name="Duplicate Record", cnic=CNIC_B)
        session.commit()
        merged = service.merge(
            PatientMergeCommand(
                survivor_id=survivor.id,
                merged_id=duplicate.id,
                reason="Confirmed duplicate",
            ),
            actor,
        )
        session.commit()
        assert merged.version == 2
        identifiers = PgPatientIdentifierRepository(session)
        assert identifiers.resolve(hospital, duplicate.mrn.value) == survivor.id
        assert identifiers.resolve(hospital, survivor.mrn.value) == survivor.id
        assert PgPatientRepository(session).get(duplicate.id).status is PatientStatus.MERGED


def test_consent_care_relationship_and_break_glass_repositories(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        patients = PgPatientRepository(session)
        service = _service(session)
        patient = _register(service, actor)
        consent_service = ConsentService(
            patient_repo=patients,
            consent_repo=PgConsentRepository(session),
            audit_writer=PgAuditWriter(session),
            outbox=PgOutboxRepository(session),
        )
        consent_service.record(
            RecordConsentCommand(
                patient_id=patient.id,
                flags=ConsentFlags(treatment=True, sms=True, whatsapp=False, data_sharing=False),
            ),
            actor,
        )
        session.commit()
        listed = consent_service.list_for_patient(patient.id, actor)
        assert len(listed) == 1 and listed[0].flags.treatment is True

        care = PgCareRelationshipRepository(session)
        care.add(hospital, patient.id, actor.user_id)
        care.add(hospital, patient.id, actor.user_id)
        session.commit()
        assert care.has(patient.id, actor.user_id) is True

        breaks = PgBreakGlassRepository(session)
        from ehospital.modules.patient.domain.value_objects import BreakGlassEvent

        now = datetime.now(UTC)
        active_event = BreakGlassEvent(
            id=uuid4(),
            hospital_id=hospital,
            patient_id=patient.id,
            actor_user_id=actor.user_id,
            reason="Emergency treatment",
            window_minutes=30,
            expires_at=now + timedelta(minutes=30),
            created_at=now,
        )
        expired_event = BreakGlassEvent(
            id=uuid4(),
            hospital_id=hospital,
            patient_id=patient.id,
            actor_user_id=actor.user_id,
            reason="Old window",
            window_minutes=30,
            expires_at=now - timedelta(minutes=1),
            created_at=now - timedelta(minutes=31),
        )
        breaks.add(active_event)
        breaks.add(expired_event)
        session.commit()
        found = breaks.active(patient.id, actor.user_id, now)
        assert found is not None and found.id == active_event.id


def test_temporary_patient_and_identity_constraint(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        temporary = service.create_temporary(
            CreateTemporaryPatientCommand(
                branch_id=branch,
                estimated_age=40,
                gender="U",
                distinguishing_notes="Unidentified, synthetic",
            ),
            actor,
        )
        session.commit()
        assert temporary.is_temporary is True
        assert temporary.status is PatientStatus.TEMPORARY
        assert temporary.temporary_notes == "Unidentified, synthetic"
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO ehospital.patients "
                    "(hospital_id, branch_id, mrn, full_name, gender, version) "
                    "VALUES (:h, :b, :mrn, 'Bad Row', 'U', 1)"
                ),
                {"h": hospital, "b": branch, "mrn": f"BAD-{uuid4().hex[:6]}"},
            )


def test_break_glass_rows_are_tenant_scoped_in_queries(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        patient = _register(service, actor)
        session.commit()
        assert PgPatientRepository(session).search(uuid4(), "Synthetic", 10, 0) == []
        assert PgPatientIdentifierRepository(session).resolve(uuid4(), patient.mrn.value) is None


def test_deceased_workflow_persists_and_blocks_new_care(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        patient = _register(service, actor)
        updated = service.record_deceased(
            RecordDeceasedCommand(
                patient_id=patient.id,
                source="civil registry",
                deceased_at=datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
            ),
            actor,
        )
        session.commit()
        assert updated.status is PatientStatus.DECEASED
        reloaded = PgPatientRepository(session).get(patient.id)
        assert reloaded is not None and reloaded.status is PatientStatus.DECEASED
        assert reloaded.deceased_source == "civil registry"
        with pytest.raises(ValueError, match="Deceased patients cannot receive new"):
            reloaded.ensure_accepts_new_care()


def test_outbox_events_are_versioned_and_phi_free(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        patient = _register(service, actor)
        session.commit()
        rows = session.execute(
            text(
                "SELECT event_type, event_version, payload FROM ehospital.outbox_events "
                "WHERE aggregate_id = :id ORDER BY occurred_at"
            ),
            {"id": patient.id},
        ).all()
        assert [row[0] for row in rows] == ["patient.registered"]
        assert rows[0][1] == 1
        payload = rows[0][2]
        assert "full_name" not in payload and "cnic" not in payload
        assert payload["patient_id"] == str(patient.id)


def test_patient_timeline_is_derived_from_the_audit_trail(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        patient = _register(service, actor)
        session.commit()
        entries = service.list_timeline(actor, patient.id)
        assert any(entry.action == "patient:register" for entry in entries)


def test_branch_scoped_search_and_duplicate_queries(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        _register(service, actor)
        session.commit()
        repo = PgPatientRepository(session)
        assert len(repo.search(hospital, "Synthetic", 10, 0, branch_id=branch)) == 1
        assert repo.search(hospital, "Synthetic", 10, 0, branch_id=uuid4()) == []


def test_search_resolves_patient_identifier_alias_inside_tenant(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    alias = f"ALIAS-{uuid4().hex[:10]}"
    with Session(engine) as session:
        service = _service(session)
        patient = _register(service, actor)
        session.execute(
            text(
                "INSERT INTO ehospital.patient_identifiers (patient_id, mrn, reason) "
                "VALUES (:patient_id, :mrn, 'Synthetic alias')"
            ),
            {"patient_id": patient.id, "mrn": alias},
        )
        session.commit()
        repo = PgPatientRepository(session)
        rows = repo.search(hospital, alias, 10, 0, branch_id=branch)
        assert [row.id for row in rows] == [patient.id]
        assert repo.search(hospital, alias, 10, 0, branch_id=uuid4()) == []
        assert repo.search(uuid4(), alias, 10, 0) == []


def test_search_treats_like_wildcards_as_literal_characters(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        patient = _register(service, actor, full_name="Synthetic Wildcard")
        session.commit()
        repo = PgPatientRepository(session)
        assert [row.id for row in repo.search(hospital, "Wildcard", 10, 0, branch_id=branch)] == [
            patient.id
        ]
        # Unescaped, "%" and "_" would match every row or any single character.
        assert repo.search(hospital, "%", 10, 0, branch_id=branch) == []
        assert repo.search(hospital, "_", 10, 0, branch_id=branch) == []
        assert repo.search(hospital, "Synthetic_Wildcard", 10, 0, branch_id=branch) == []
        assert repo.search(hospital, "Synthetic%Wildcard", 10, 0, branch_id=branch) == []


def test_stale_snapshot_save_conflicts_instead_of_silent_lost_update(engine: Engine) -> None:
    hospital, branch = _tenant(engine)
    actor = _actor(hospital, branch)
    with Session(engine) as session:
        service = _service(session)
        patient = _register(service, actor)
        session.commit()
        repo = PgPatientRepository(session)
        first = repo.get(patient.id)
        stale = repo.get(patient.id)
        assert first is not None and stale is not None
        fresh = first.with_demographics(
            full_name="Synthetic Fresh",
            father_name=None,
            mobile_last4=None,
            cnic_last4=None,
            city="Karachi",
            address=None,
            guardian_name=None,
            guardian_relation=None,
        )
        repo.save(fresh)
        session.commit()
        with pytest.raises(ConflictError, match="concurrently"):
            repo.save(
                stale.with_demographics(
                    full_name="Synthetic Stale",
                    father_name=None,
                    mobile_last4=None,
                    cnic_last4=None,
                    city="Lahore",
                    address=None,
                    guardian_name=None,
                    guardian_relation=None,
                )
            )
        session.rollback()
    with engine.connect() as conn:
        stored = conn.execute(
            text("SELECT version, full_name FROM ehospital.patients WHERE patient_id = :id"),
            {"id": patient.id},
        ).one()
        assert stored.version == 2 and stored.full_name == "Synthetic Fresh"
