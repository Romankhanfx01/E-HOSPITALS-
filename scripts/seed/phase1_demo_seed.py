"""Deterministic Phase 1 demo seed — SYNTHETIC DATA ONLY.

Never seed real patient data in any environment. All identifiers are derived
from fixed UUID5 namespaces, so re-running the script is idempotent and the
demo, QA report and screenshots always describe the same fixture.

Usage (from the repository root):
  DATABASE_URL="postgresql+psycopg://ehospital:ehospital@localhost:5432/ehospital" \
    uv run --project apps/api python scripts/seed/phase1_demo_seed.py

The script assumes migrations have already been applied (alembic upgrade head).
"""

from __future__ import annotations

import os
from uuid import UUID, uuid5

from ehospital.modules.identity.domain.value_objects import PasswordHash
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

NAMESPACE = UUID("5f2a1c8e-9d74-4f0b-a1c2-6e5d4b3a2f10")
HOSPITAL_ID = uuid5(NAMESPACE, "hospital:demo")
BRANCH_MAIN = uuid5(NAMESPACE, "branch:main")
BRANCH_ANNEX = uuid5(NAMESPACE, "branch:annex")
USER_ADMIN = uuid5(NAMESPACE, "user:admin")
USER_RECEPTION = uuid5(NAMESPACE, "user:reception")
USER_DOCTOR = uuid5(NAMESPACE, "user:doctor")
USER_AUDITOR = uuid5(NAMESPACE, "user:auditor")
ROLE_ADMIN = uuid5(NAMESPACE, "role:admin")
ROLE_RECEPTION = uuid5(NAMESPACE, "role:reception")
ROLE_DOCTOR = uuid5(NAMESPACE, "role:doctor")
ROLE_AUDITOR = uuid5(NAMESPACE, "role:auditor")
DEMO_PASSWORD = "DemoPass123!"

PATIENTS = (
    ("100001", "Synthetic Adult One", "1990-01-01", "F", "35202-1234567-9"),
    ("100002", "Synthetic Adult Two", "1985-05-12", "M", "35202-7654321-1"),
    ("100003", "Synthetic Minor", "2018-03-08", "F", None),
)


def _uid(key: str) -> UUID:
    return uuid5(NAMESPACE, key)


def _hospital_code() -> str:
    return str(HOSPITAL_ID).replace("-", "")[:4].upper()


def _mrn(sequence: int) -> str:
    return f"MRN-{_hospital_code()}-2026-{sequence:05d}"


def seed(session: Session) -> dict[str, int]:
    counts = {"hospitals": 0, "branches": 0, "users": 0, "patients": 0, "consents": 0}
    session.execute(
        text(
            "INSERT INTO ehospital.hospitals (hospital_id, code, name) "
            "VALUES (:id, 'DEMO', 'Synthetic Demo Hospital') ON CONFLICT DO NOTHING"
        ),
        {"id": HOSPITAL_ID},
    )
    counts["hospitals"] = (
        session.execute(
            text("SELECT 1 FROM ehospital.hospitals WHERE hospital_id = :id"),
            {"id": HOSPITAL_ID},
        ).scalar_one_or_none()
        is not None
    )

    for branch_id, code, name in (
        (BRANCH_MAIN, "MAIN", "Synthetic Main Branch"),
        (BRANCH_ANNEX, "ANNEX", "Synthetic Annex Branch"),
    ):
        session.execute(
            text(
                "INSERT INTO ehospital.branches (branch_id, hospital_id, code, name, status) "
                "VALUES (:id, :hospital, :code, :name, 'ACTIVE') ON CONFLICT DO NOTHING"
            ),
            {"id": branch_id, "hospital": HOSPITAL_ID, "code": code, "name": name},
        )
    counts["branches"] = 2

    password_hash = PasswordHash.from_plain(DEMO_PASSWORD).value
    users = (
        (USER_ADMIN, "demo.admin", "Hospital Admin", ROLE_ADMIN),
        (USER_RECEPTION, "demo.reception", "Receptionist", ROLE_RECEPTION),
        (USER_DOCTOR, "demo.doctor", "Doctor", ROLE_DOCTOR),
        (USER_AUDITOR, "demo.auditor", "Auditor", ROLE_AUDITOR),
    )
    for user_id, username, full_name, _ in users:
        session.execute(
            text(
                "INSERT INTO ehospital.users "
                "(user_id, hospital_id, branch_id, username, full_name, email, password_hash, status) "
                "VALUES (:id, :hospital, :branch, :username, :name, :email, :hash, 'ACTIVE') "
                "ON CONFLICT DO NOTHING"
            ),
            {
                "id": user_id,
                "hospital": HOSPITAL_ID,
                "branch": BRANCH_MAIN,
                "username": username,
                "name": full_name,
                "email": f"{username}@synthetic.example.invalid",
                "hash": password_hash,
            },
        )
    counts["users"] = len(users)

    role_permissions = {
        ROLE_ADMIN: (
            "organization:manage",
            "organization:read",
            "user:manage",
            "role:manage",
            "patient:read",
            "patient:write",
            "patient:merge",
            "patient:emergency",
            "patient:break_glass",
            "audit:read",
        ),
        ROLE_RECEPTION: (
            "patient:read",
            "patient:write",
            "patient:emergency",
            "patient:break_glass",
        ),
        ROLE_DOCTOR: ("patient:read", "patient:break_glass", "organization:read"),
        ROLE_AUDITOR: ("audit:read", "organization:read", "patient:read"),
    }
    for role_id, code, name in (
        (ROLE_ADMIN, "demo_admin", "Demo Admin"),
        (ROLE_RECEPTION, "demo_reception", "Demo Reception"),
        (ROLE_DOCTOR, "demo_doctor", "Demo Doctor"),
        (ROLE_AUDITOR, "demo_auditor", "Demo Auditor"),
    ):
        session.execute(
            text(
                "INSERT INTO ehospital.roles (role_id, hospital_id, code, name) "
                "VALUES (:id, :hospital, :code, :name) "
                "ON CONFLICT (role_id) DO UPDATE SET code = EXCLUDED.code, name = EXCLUDED.name"
            ),
            {
                "id": role_id,
                "hospital": HOSPITAL_ID,
                "code": code,
                "name": name,
            },
        )
        session.execute(
            text(
                "INSERT INTO ehospital.role_permissions (role_id, permission_id) "
                "SELECT :role, permission_id FROM ehospital.permissions WHERE code = :code "
                "ON CONFLICT DO NOTHING"
            ),
            [{"role": role_id, "code": code} for code in role_permissions[role_id]],
        )

    for user_id, _, _, role_id in users:
        session.execute(
            text(
                "INSERT INTO ehospital.user_roles (user_role_id, hospital_id, user_id, role_id) "
                "VALUES (:id, :hospital, :user, :role) ON CONFLICT DO NOTHING"
            ),
            {
                "id": _uid(f"user_role:{user_id}"),
                "hospital": HOSPITAL_ID,
                "user": user_id,
                "role": role_id,
            },
        )

    for index, (_seq, name, dob, gender, _cnic) in enumerate(PATIENTS, start=1):
        patient_id = _uid(f"patient:{index}")
        session.execute(
            text(
                "INSERT INTO ehospital.patients "
                "(patient_id, hospital_id, branch_id, mrn, full_name, gender, date_of_birth, "
                " version, status, created_by) "
                "VALUES (:id, :hospital, :branch, :mrn, :name, :gender, :dob, 1, 'ACTIVE', :actor) "
                "ON CONFLICT DO NOTHING"
            ),
            {
                "id": patient_id,
                "hospital": HOSPITAL_ID,
                "branch": BRANCH_MAIN if index < 3 else BRANCH_ANNEX,
                "mrn": _mrn(index),
                "name": name,
                "gender": gender,
                "dob": dob,
                "actor": USER_RECEPTION,
            },
        )
        session.execute(
            text(
                "INSERT INTO ehospital.patient_consents "
                "(consent_id, patient_id, treatment, sms, whatsapp, data_sharing, recorded_on, "
                " captured_by, reason) "
                "VALUES (:id, :patient, true, true, false, false, CURRENT_DATE, :actor, "
                "'synthetic demo consent') ON CONFLICT DO NOTHING"
            ),
            {
                "id": _uid(f"consent:{index}"),
                "patient": patient_id,
                "actor": USER_RECEPTION,
            },
        )
    counts["patients"] = len(PATIENTS)
    counts["consents"] = len(PATIENTS)

    session.execute(
        text(
            "INSERT INTO ehospital.care_relationships "
            "(hospital_id, patient_id, doctor_user_id, relationship_type) "
            "SELECT :hospital, patient_id, :doctor, 'ASSIGNED' FROM ehospital.patients "
            "WHERE hospital_id = :hospital ON CONFLICT DO NOTHING"
        ),
        {"hospital": HOSPITAL_ID, "doctor": USER_DOCTOR},
    )
    session.commit()
    return counts


def main() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is required")
    engine = create_engine(url)
    with Session(engine) as session:
        counts = seed(session)
    engine.dispose()
    print("Synthetic Phase 1 demo seed complete:", counts)
    print(f"Demo login: demo.admin / {DEMO_PASSWORD} (change in real environments)")


if __name__ == "__main__":
    main()
