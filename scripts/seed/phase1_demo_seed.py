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
from ehospital.modules.patient.domain.value_objects import MRN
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
STAFF_DOCTOR = uuid5(NAMESPACE, "staff:doctor")
DOCTOR_DEMO = uuid5(NAMESPACE, "doctor:demo")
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
    """Generate an MRN matching the domain format: CODE-YYYY-NNNNNN."""
    return MRN.format(_hospital_code(), 2026, sequence).value


def seed(session: Session) -> dict[str, int]:
    counts = {
        "hospitals": 0,
        "branches": 0,
        "users": 0,
        "staff": 0,
        "doctors": 0,
        "patients": 0,
        "consents": 0,
    }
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

    # Phase 2 synthetic clinician fixture: appointments reference doctors,
    # not identity users directly. Resolve by natural keys so reruns repair
    # partial fixtures instead of silently leaving a broken reference.
    existing_staff = session.execute(
        text(
            "SELECT staff_id FROM ehospital.staff WHERE user_id=:user_id "
            "OR (hospital_id=:hospital AND employee_no='DEMO-DOC-001')"
        ),
        {"user_id": USER_DOCTOR, "hospital": HOSPITAL_ID},
    ).scalar_one_or_none()
    if existing_staff is None:
        session.execute(
            text(
                "INSERT INTO ehospital.staff "
                "(staff_id, hospital_id, user_id, employee_no, full_name, branch_id, email, designation) "
                "VALUES (:id, :hospital, :user_id, 'DEMO-DOC-001', 'Synthetic Demo Doctor', :branch, "
                "'demo.doctor@synthetic.example.invalid', 'Consultant')"
            ),
            {
                "id": STAFF_DOCTOR,
                "hospital": HOSPITAL_ID,
                "user_id": USER_DOCTOR,
                "branch": BRANCH_MAIN,
            },
        )
        staff_id = STAFF_DOCTOR
    else:
        staff_id = existing_staff
        session.execute(
            text(
                "UPDATE ehospital.staff SET hospital_id=:hospital, user_id=:user_id, "
                "employee_no='DEMO-DOC-001', full_name='Synthetic Demo Doctor', branch_id=:branch, "
                "email='demo.doctor@synthetic.example.invalid', designation='Consultant' "
                "WHERE staff_id=:id"
            ),
            {
                "id": staff_id,
                "hospital": HOSPITAL_ID,
                "user_id": USER_DOCTOR,
                "branch": BRANCH_MAIN,
            },
        )
    existing_doctor = session.execute(
        text(
            "SELECT doctor_id FROM ehospital.doctors WHERE doctor_id=:id OR staff_id=:staff"
        ),
        {"id": DOCTOR_DEMO, "staff": staff_id},
    ).scalar_one_or_none()
    if existing_doctor is None:
        session.execute(
            text(
                "INSERT INTO ehospital.doctors "
                "(doctor_id, staff_id, hospital_id, branch_id, registration_no, specialty, credential_expiry) "
                "VALUES (:id, :staff, :hospital, :branch, 'SYN-DOC-001', 'General Medicine', '2027-12-31')"
            ),
            {
                "id": DOCTOR_DEMO,
                "staff": staff_id,
                "hospital": HOSPITAL_ID,
                "branch": BRANCH_MAIN,
            },
        )
    else:
        session.execute(
            text(
                "UPDATE ehospital.doctors SET doctor_id=:id, staff_id=:staff, hospital_id=:hospital, "
                "branch_id=:branch, registration_no='SYN-DOC-001', specialty='General Medicine', "
                "credential_expiry='2027-12-31' "
                "WHERE doctor_id=:existing OR staff_id=:staff"
            ),
            {
                "id": DOCTOR_DEMO,
                "existing": existing_doctor,
                "staff": staff_id,
                "hospital": HOSPITAL_ID,
                "branch": BRANCH_MAIN,
            },
        )
    doctor_id = session.execute(
        text("SELECT doctor_id FROM ehospital.doctors WHERE staff_id=:staff"),
        {"staff": staff_id},
    ).scalar_one()
    if staff_id != STAFF_DOCTOR or doctor_id != DOCTOR_DEMO:
        raise RuntimeError("synthetic clinician fixture could not be reconciled")
    counts["staff"] = 1
    counts["doctors"] = 1

    role_permissions = {
        ROLE_ADMIN: (
            "organization:manage",
            "organization:read",
            "organization:schedule_manage",
            "organization:schedule_read",
            "user:manage",
            "role:manage",
            "patient:read",
            "patient:write",
            "patient:merge",
            "patient:emergency",
            "patient:break_glass",
            "audit:read",
            "medicine:read",
            "medicine:manage",
            "order:create",
            "order:credit_override",
            "reception:visit_manage",
            "reception:queue_manage",
            "reception:queue_read",
            "clinical:consultation_view",
            "clinical:consultation_manage",
            "clinical:consultation_finalize",
            "clinical:consultation_addendum",
            "clinical:prescription_read",
            "clinical:prescription_create",
            "clinical:prescription_finalize",
            "lab:catalogue_read",
            "lab:catalogue_manage",
            "lab:catalogue_approve",
            "lab:order_read",
            "lab:order_manage",
            "lab:sample_read",
            "lab:sample_manage",
            "lab:result_read",
            "lab:result_enter",
            "lab:result_verify",
            "lab:result_amend",
            "lab:critical_read",
            "lab:critical_manage",
            "lab:critical_acknowledge",
            "lab:qc_read",
            "lab:qc_manage",
            "lab:qc_resolve",
            "lab:qc_override",
            "lab:publish_read",
            "lab:report_read",
            "lab:notification_read",
            "lab:critical_escalation_read",
            "pharmacy:stock_read",
            "pharmacy:stock_manage",
            "pharmacy:stock_approve",
            "pharmacy:purchase_read",
            "pharmacy:purchase_manage",
            "pharmacy:dispense_read",
            "pharmacy:dispense_manage",
            "pharmacy:dispense_verify",
            "pharmacy:sale_read",
            "pharmacy:sale_manage",
            "pharmacy:return_read",
            "pharmacy:return_manage",
            "pharmacy:controlled_read",
            "pharmacy:controlled_manage",
            "pharmacy:controlled_approve",
            "pharmacy:alert_read",
            "radiology:order",
            "radiology:read",
            "radiology:manage",
            "radiology:report",
            "radiology:refund",
        ),
        ROLE_RECEPTION: (
            "patient:read",
            "patient:write",
            "patient:emergency",
            "patient:break_glass",
            "reception:appointment_manage",
            "reception:visit_manage",
            "reception:queue_manage",
            "reception:queue_read",
            "organization:schedule_read",
        ),
        ROLE_DOCTOR: (
            "patient:read",
            "patient:break_glass",
            "organization:read",
            "organization:schedule_read",
            "medicine:read",
            "clinical:consultation_view",
            "clinical:consultation_manage",
            "clinical:consultation_finalize",
            "clinical:consultation_addendum",
            "clinical:prescription_read",
            "clinical:prescription_create",
            "clinical:prescription_finalize",
            "lab:catalogue_read",
            "lab:order_read",
            "lab:order_manage",
            "lab:sample_read",
            "lab:result_read",
            "lab:critical_read",
            "lab:critical_acknowledge",
            "lab:qc_read",
            "lab:publish_read",
            "lab:report_read",
            "lab:notification_read",
            "lab:critical_escalation_read",
            "radiology:read",
            "radiology:report",
        ),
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
        # Keep re-runs idempotent while repairing pre-0008 demo seeds whose
        # legacy `MRN-CODE-YYYY-NNNNN` values did not match the domain format.
        # Refuse to steal a target MRN (including an alias) from another patient.
        target_mrn = _mrn(index)
        conflict = session.execute(
            text(
                "SELECT patient_id FROM ehospital.patients "
                "WHERE hospital_id = :hospital AND mrn = :mrn AND patient_id <> :id "
                "UNION ALL "
                "SELECT i.patient_id FROM ehospital.patient_identifiers i "
                "JOIN ehospital.patients p ON p.patient_id = i.patient_id "
                "WHERE p.hospital_id = :hospital AND i.mrn = :mrn AND i.patient_id <> :id "
                "LIMIT 1"
            ),
            {"id": patient_id, "hospital": HOSPITAL_ID, "mrn": target_mrn},
        ).scalar_one_or_none()
        if conflict is not None:
            raise RuntimeError(
                f"Cannot repair demo patient {patient_id}: MRN {target_mrn} "
                f"is already owned by patient {conflict}"
            )
        previous_mrn = session.execute(
            text(
                "SELECT mrn FROM ehospital.patients "
                "WHERE patient_id = :id AND hospital_id = :hospital"
            ),
            {"id": patient_id, "hospital": HOSPITAL_ID},
        ).scalar_one_or_none()
        if previous_mrn and previous_mrn != target_mrn:
            previous_owner = session.execute(
                text(
                    "SELECT patient_id FROM ehospital.patient_identifiers "
                    "WHERE mrn = :mrn"
                ),
                {"mrn": previous_mrn},
            ).scalar_one_or_none()
            if previous_owner is not None and previous_owner != patient_id:
                raise RuntimeError(
                    f"Cannot preserve legacy MRN {previous_mrn}: it is already "
                    f"aliased to patient {previous_owner}"
                )
            session.execute(
                text(
                    "INSERT INTO ehospital.patient_identifiers (patient_id, mrn, reason) "
                    "VALUES (:id, :mrn, 'legacy synthetic demo MRN repair') "
                    "ON CONFLICT (mrn) DO NOTHING"
                ),
                {"id": patient_id, "mrn": previous_mrn},
            )
        session.execute(
            text(
                "UPDATE ehospital.patients SET mrn = :mrn "
                "WHERE patient_id = :id AND hospital_id = :hospital"
            ),
            {"id": patient_id, "hospital": HOSPITAL_ID, "mrn": target_mrn},
        )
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
    # Keep the allocator ahead of every current or aliased demo MRN so a real
    # registration cannot collide with an existing row when the counter is stale.
    highest_sequence = session.execute(
        text(
            "SELECT COALESCE(MAX(sequence_number), 0) FROM ("
            "  SELECT CAST(right(mrn, 6) AS integer) AS sequence_number "
            "  FROM ehospital.patients "
            "  WHERE hospital_id = :hospital AND mrn ~ '^[A-Z0-9]{2,10}-2026-[0-9]{6}$' "
            "  UNION ALL "
            "  SELECT CAST(right(i.mrn, 6) AS integer) "
            "  FROM ehospital.patient_identifiers i "
            "  JOIN ehospital.patients p ON p.patient_id = i.patient_id "
            "  WHERE p.hospital_id = :hospital AND i.mrn ~ '^[A-Z0-9]{2,10}-2026-[0-9]{6}$' "
            ") AS existing_mrns"
        ),
        {"hospital": HOSPITAL_ID},
    ).scalar_one()
    session.execute(
        text(
            "INSERT INTO ehospital.mrn_sequences (hospital_id, year, last_sequence) "
            "VALUES (:hospital, 2026, :last_sequence) "
            "ON CONFLICT (hospital_id, year) DO UPDATE SET last_sequence = GREATEST("
            "ehospital.mrn_sequences.last_sequence, EXCLUDED.last_sequence)"
        ),
        {
            "hospital": HOSPITAL_ID,
            "last_sequence": max(len(PATIENTS), int(highest_sequence)),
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
    counts.update(_seed_phase2_fixtures(session))
    counts.update(_seed_phase3_fixtures(session))
    counts.update(_seed_phase4_fixtures(session))
    session.commit()
    return counts


def _seed_phase4_fixtures(session: Session) -> dict[str, int]:
    """Deterministic synthetic Phase 4 pharmacy fixtures (no clinical data)."""
    unit_id = _uid("unit:tablet")
    session.execute(
        text(
            """INSERT INTO ehospital.medicine_units
               (unit_id, hospital_id, code, name, created_by)
               VALUES (:id, :hospital, 'TAB', 'Tablet', :actor) ON CONFLICT DO NOTHING"""
        ),
        {"id": unit_id, "hospital": HOSPITAL_ID, "actor": USER_ADMIN},
    )
    for code in ("SYN-MED-001", "SYN-MED-002", "SYN-MED-003", "SYN-MED-004"):
        session.execute(
            text(
                "UPDATE ehospital.medicines SET unit_id = :unit WHERE hospital_id = :hospital "
                "AND code = :code AND unit_id IS NULL"
            ),
            {"unit": unit_id, "hospital": HOSPITAL_ID, "code": code},
        )
    controlled_medicine = _uid("medicine:SYN-MED-005")
    session.execute(
        text(
            """INSERT INTO ehospital.medicines
               (medicine_id, hospital_id, code, generic_name, brand_name, strength,
                dosage_form, active_ingredient, unit, unit_id, storage_class,
                prescription_only, controlled, controlled_drug, status, version)
               VALUES (:id, :hospital, 'SYN-MED-005', 'Morphine', 'Morphine 10 mg',
                       '10 mg', 'TABLET', 'morphine', 'TAB', :unit, 'CONTROLLED',
                       true, true, true, 'ACTIVE', 1)
               ON CONFLICT DO NOTHING"""
        ),
        {"id": controlled_medicine, "hospital": HOSPITAL_ID, "unit": unit_id},
    )
    for code, prescription_only in (
        ("SYN-MED-002", True),
        ("SYN-MED-005", True),
    ):
        session.execute(
            text(
                "UPDATE ehospital.medicines SET prescription_only = true "
                "WHERE hospital_id = :hospital AND code = :code"
            ),
            {"hospital": HOSPITAL_ID, "code": code},
        )
    batches = (
        ("SYN-BATCH-PARA-1", "SYN-MED-001", "2028-06-30", "20"),
        ("SYN-BATCH-PARA-2", "SYN-MED-001", "2028-12-31", "15"),
        ("SYN-BATCH-AMOX-1", "SYN-MED-002", "2028-09-30", "12"),
    )
    for batch_no, med_code, expiry, qty in batches:
        session.execute(
            text(
                """INSERT INTO ehospital.medicine_batches
                   (batch_id, hospital_id, branch_id, medicine_id, batch_no, expiry_date,
                    quantity_on_hand, unit_cost, status, created_by, updated_by)
                   VALUES (:id, :hospital, :branch,
                     (SELECT medicine_id FROM ehospital.medicines
                       WHERE hospital_id = :hospital AND code = :code),
                     :batch_no, CAST(:expiry AS date), :qty, 1.0000, 'AVAILABLE', :actor, :actor)
                   ON CONFLICT DO NOTHING"""
            ),
            {
                "id": _uid(f"batch:{batch_no}"),
                "hospital": HOSPITAL_ID,
                "branch": BRANCH_MAIN,
                "code": med_code,
                "batch_no": batch_no,
                "expiry": expiry,
                "qty": qty,
                "actor": USER_ADMIN,
            },
        )
    for branch in (BRANCH_MAIN, BRANCH_ANNEX):
        session.execute(
            text(
                """INSERT INTO ehospital.pharmacy_alert_config
                   (hospital_id, branch_id, low_stock_threshold, near_expiry_days, updated_by)
                   VALUES (:hospital, :branch, 10, 90, :actor) ON CONFLICT DO NOTHING"""
            ),
            {"hospital": HOSPITAL_ID, "branch": branch, "actor": USER_ADMIN},
        )
    return {"medicine_units": 1, "controlled_medicines": 1, "synthetic_batches": len(batches)}


def _seed_phase3_fixtures(session: Session) -> dict[str, int]:
    """Deterministic synthetic Phase 3.1 laboratory fixtures (no clinical data)."""
    department_id = _uid("department:lab")
    session.execute(
        text(
            """INSERT INTO ehospital.departments
               (department_id, hospital_id, branch_id, code, name, department_type,
                status, head_user_id)
               VALUES (:id, :hospital, :branch, 'LAB', 'Synthetic Laboratory',
                       'LABORATORY', 'ACTIVE', :head)
               ON CONFLICT (department_id) DO UPDATE SET
                 head_user_id = EXCLUDED.head_user_id,
                 name = EXCLUDED.name,
                 status = EXCLUDED.status"""
        ),
        {
            "id": department_id,
            "hospital": HOSPITAL_ID,
            "branch": BRANCH_MAIN,
            "head": USER_ADMIN,
        },
    )
    return {"lab_departments": 1}


def _seed_phase2_fixtures(session: Session) -> dict[str, int]:
    """Deterministic synthetic Phase 2 OPD fixtures (no real clinical data)."""
    doctor_id = session.execute(
        text("SELECT doctor_id FROM ehospital.doctors WHERE staff_id=:staff"),
        {"staff": STAFF_DOCTOR},
    ).scalar_one()

    for weekday in range(1, 6):
        session.execute(
            text(
                """INSERT INTO ehospital.doctor_schedules
                   (schedule_id, hospital_id, branch_id, doctor_id, weekday, start_time, end_time,
                    slot_minutes, slot_duration_minutes, maximum_patients, valid_from, active,
                    created_by, updated_by)
                   VALUES (:id, :hospital, :branch, :doctor, :weekday, '09:00', '17:00',
                           15, 15, 20, DATE '2026-01-01', true, :actor, :actor)
                   ON CONFLICT DO NOTHING"""
            ),
            {
                "id": _uid(f"schedule:demo:{weekday}"),
                "hospital": HOSPITAL_ID,
                "branch": BRANCH_MAIN,
                "doctor": doctor_id,
                "weekday": weekday,
                "actor": USER_ADMIN,
            },
        )

    medicines = (
        (
            "SYN-MED-001",
            "Paracetamol",
            "Paracetamol 500 mg",
            "500 mg",
            "TABLET",
            "paracetamol",
            "TABLET",
        ),
        (
            "SYN-MED-002",
            "Amoxicillin",
            "Amoxicillin 500 mg",
            "500 mg",
            "CAPSULE",
            "amoxicillin",
            "CAPSULE",
        ),
        (
            "SYN-MED-003",
            "Ibuprofen",
            "Ibuprofen 400 mg",
            "400 mg",
            "TABLET",
            "ibuprofen",
            "TABLET",
        ),
        (
            "SYN-MED-004",
            "Cetirizine",
            "Cetirizine 10 mg",
            "10 mg",
            "TABLET",
            "cetirizine",
            "TABLET",
        ),
    )
    medicine_ids = {}
    for code, generic, brand, strength, form, ingredient, unit in medicines:
        medicine_id = _uid(f"medicine:{code}")
        medicine_ids[code] = medicine_id
        session.execute(
            text(
                """INSERT INTO ehospital.medicines
                   (medicine_id, hospital_id, code, generic_name, brand_name, strength,
                    dosage_form, active_ingredient, unit, status, version)
                   VALUES (:id, :hospital, :code, :generic, :brand, :strength, :form,
                           :ingredient, :unit, 'ACTIVE', 1)
                   ON CONFLICT DO NOTHING"""
            ),
            {
                "id": medicine_id,
                "hospital": HOSPITAL_ID,
                "code": code,
                "generic": generic,
                "brand": brand,
                "strength": strength,
                "form": form,
                "ingredient": ingredient,
                "unit": unit,
            },
        )

    services = (
        ("SYN-SVC-OPD", "OPD Consultation", "OPD", "1500.00"),
        ("SYN-SVC-CBC", "Complete Blood Count", "LAB", "800.00"),
        ("SYN-SVC-CXR", "Chest X-Ray", "RADIOLOGY", "1200.00"),
    )
    for code, name, category, amount in services:
        service_id = _uid(f"service:{code}")
        session.execute(
            text(
                """INSERT INTO ehospital.service_catalog
                   (service_id, hospital_id, code, name, category, status)
                   VALUES (:id, :hospital, :code, :name, :category, 'ACTIVE')
                   ON CONFLICT DO NOTHING"""
            ),
            {
                "id": service_id,
                "hospital": HOSPITAL_ID,
                "code": code,
                "name": name,
                "category": category,
            },
        )
        for branch_id in (BRANCH_MAIN, BRANCH_ANNEX):
            session.execute(
                text(
                    """INSERT INTO ehospital.service_prices
                       (service_price_id, service_id, branch_id, payer_code, amount,
                        effective_from, created_by)
                       VALUES (:id, :service, :branch, 'SELF', :amount, DATE '2026-01-01', :actor)
                       ON CONFLICT DO NOTHING"""
                ),
                {
                    "id": _uid(f"price:{code}:{branch_id}"),
                    "service": service_id,
                    "branch": branch_id,
                    "amount": amount,
                    "actor": USER_ADMIN,
                },
            )

    patient_two = _uid("patient:2")
    session.execute(
        text(
            """INSERT INTO ehospital.patient_allergies
               (allergy_id, hospital_id, patient_id, allergen, recorded_by)
               VALUES (:id, :hospital, :patient, 'amoxicillin', :actor)
               ON CONFLICT DO NOTHING"""
        ),
        {
            "id": _uid("allergy:patient:2:amoxicillin"),
            "hospital": HOSPITAL_ID,
            "patient": patient_two,
            "actor": USER_RECEPTION,
        },
    )

    session.execute(
        text(
            """INSERT INTO ehospital.appointments
               (appointment_id, hospital_id, branch_id, patient_id, doctor_id, schedule_id,
                appointment_at, scheduled_at, appointment_no, status, booking_channel, source,
                created_by, updated_by)
               VALUES (:id, :hospital, :branch, :patient, :doctor, :schedule,
                       TIMESTAMPTZ '2026-12-28 09:00:00+05', TIMESTAMPTZ '2026-12-28 09:00:00+05',
                       'A-SYN-002', 'BOOKED', 'STAFF', 'BOOKED', :actor, :actor)
               ON CONFLICT DO NOTHING"""
        ),
        {
            "id": _uid("appointment:syn:002"),
            "hospital": HOSPITAL_ID,
            "branch": BRANCH_MAIN,
            "patient": patient_two,
            "doctor": doctor_id,
            "schedule": _uid("schedule:demo:1"),
            "actor": USER_RECEPTION,
        },
    )
    return {
        "schedules": 5,
        "medicines": len(medicines),
        "services": len(services),
        "allergies": 1,
        "appointments": 1,
    }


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
