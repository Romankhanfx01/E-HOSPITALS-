"""PostgreSQL patient repository. CNIC is encrypted; only last4 leaves the store."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import CursorResult, Row
from sqlalchemy.orm import Session

from ehospital.config import get_settings
from ehospital.modules.patient.domain.patient import Patient
from ehospital.modules.patient.domain.ports import PatientRepository
from ehospital.modules.patient.domain.value_objects import MRN, PatientStatus
from ehospital.shared.errors import ConflictError
from ehospital.shared.field_crypto import encrypt_field, search_hash

_COLUMNS = (
    "patient_id, hospital_id, branch_id, mrn, status, full_name, father_name, "
    "date_of_birth, estimated_age, gender, mobile_last4, cnic_last4, city, address, "
    "is_temporary, temporary_notes, guardian_name, guardian_cnic_last4, guardian_relation, "
    "version, deceased_at, deceased_source"
)


def _like_pattern(value: str) -> str:
    """Escape LIKE wildcards so user input matches literally (ESCAPE '!')."""
    escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"


class PgPatientRepository(PatientRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Patient:
        m = row._mapping
        return Patient(
            id=UUID(str(m["patient_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            mrn=MRN.parse(str(m["mrn"])),
            status=PatientStatus(str(m["status"])),
            full_name=str(m["full_name"]),
            father_name=m["father_name"],
            date_of_birth=m["date_of_birth"],
            estimated_age=m["estimated_age"],
            gender=str(m["gender"]),
            mobile_last4=m["mobile_last4"],
            cnic_last4=m["cnic_last4"],
            is_temporary=bool(m["is_temporary"]),
            temporary_notes=m["temporary_notes"],
            guardian_name=m["guardian_name"],
            guardian_cnic_last4=m["guardian_cnic_last4"],
            guardian_relation=m["guardian_relation"],
            version=int(m["version"]),
            city=m["city"],
            address=m["address"],
            deceased_at=m["deceased_at"],
            deceased_source=m["deceased_source"],
        )

    def add(self, patient: Patient, *, cnic: str | None = None) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.patients
                   (patient_id, hospital_id, branch_id, mrn, status, full_name, father_name,
                    date_of_birth, estimated_age, gender, mobile_last4, cnic_last4,
                    cnic_encrypted, cnic_search_hash, city, address, is_temporary,
                    temporary_notes, guardian_name, guardian_cnic_last4, guardian_relation,
                    version, deceased_at, deceased_source)
                   VALUES (:id, :hospital_id, :branch_id, :mrn, :status, :full_name,
                    :father_name, :date_of_birth, :estimated_age, :gender, :mobile_last4,
                    :cnic_last4, :encrypted, :digest, :city, :address, :is_temporary,
                    :temporary_notes, :guardian_name, :guardian_cnic_last4, :guardian_relation,
                    :version, :deceased_at, :deceased_source)"""
            ),
            {
                "id": patient.id,
                "hospital_id": patient.hospital_id,
                "branch_id": patient.branch_id,
                "mrn": patient.mrn.value,
                "status": patient.status.value,
                "full_name": patient.full_name,
                "father_name": patient.father_name,
                "date_of_birth": patient.date_of_birth,
                "estimated_age": patient.estimated_age,
                "gender": patient.gender,
                "mobile_last4": patient.mobile_last4,
                "cnic_last4": patient.cnic_last4,
                "encrypted": encrypt_field(self._session, cnic) if cnic else None,
                "digest": search_hash(cnic) if cnic else None,
                "city": patient.city,
                "address": patient.address,
                "is_temporary": patient.is_temporary,
                "temporary_notes": patient.temporary_notes,
                "guardian_name": patient.guardian_name,
                "guardian_cnic_last4": patient.guardian_cnic_last4,
                "guardian_relation": patient.guardian_relation,
                "version": patient.version,
                "deceased_at": patient.deceased_at,
                "deceased_source": patient.deceased_source,
            },
        )

    def get(self, patient_id: UUID) -> Patient | None:
        row = self._session.execute(
            text(f"SELECT {_COLUMNS} FROM ehospital.patients WHERE patient_id = :id"),  # nosec B608 - static column list; bound params
            {"id": patient_id},
        ).first()
        return self._to_domain(row) if row else None

    def get_by_mrn(self, hospital_id: UUID, mrn: str) -> Patient | None:
        row = self._session.execute(
            text(
                f"SELECT {_COLUMNS} FROM ehospital.patients "  # nosec B608 - static column list; bound params
                "WHERE hospital_id = :hospital_id AND mrn = :mrn"
            ),
            {"hospital_id": hospital_id, "mrn": mrn},
        ).first()
        return self._to_domain(row) if row else None

    def find_by_cnic_hash(self, hospital_id: UUID, cnic_hash: bytes) -> Sequence[Patient]:
        rows = self._session.execute(
            text(
                f"""SELECT {_COLUMNS} FROM ehospital.patients
                    WHERE hospital_id = :hospital_id AND cnic_search_hash = :digest
                    ORDER BY full_name"""  # nosec B608 - static column list; bound params
            ),
            {"hospital_id": hospital_id, "digest": cnic_hash},
        ).all()
        return [self._to_domain(row) for row in rows]

    def cnic_hash_for(self, patient_id: UUID) -> bytes | None:
        value = self._session.execute(
            text("SELECT cnic_search_hash FROM ehospital.patients WHERE patient_id = :id"),
            {"id": patient_id},
        ).scalar_one_or_none()
        return bytes(value) if value is not None else None

    def search(
        self,
        hospital_id: UUID,
        q: str,
        limit: int,
        offset: int,
        branch_id: UUID | None = None,
    ) -> Sequence[Patient]:
        pattern = _like_pattern(q)
        rows = self._session.execute(
            text(
                f"""SELECT {_COLUMNS} FROM ehospital.patients p
                    WHERE p.hospital_id = :hospital_id
                      AND (CAST(:branch_id AS uuid) IS NULL
                           OR p.branch_id = CAST(:branch_id AS uuid))
                      AND (p.full_name ILIKE :pattern ESCAPE '!'
                           OR p.mrn ILIKE :pattern ESCAPE '!'
                           OR p.father_name ILIKE :pattern ESCAPE '!'
                           OR p.mobile_last4 = :digits)
                    UNION
                    SELECT {_COLUMNS} FROM ehospital.patients p
                    WHERE p.hospital_id = :hospital_id
                      AND (CAST(:branch_id AS uuid) IS NULL
                           OR p.branch_id = CAST(:branch_id AS uuid))
                      AND EXISTS (
                        SELECT 1 FROM ehospital.patient_identifiers i
                        WHERE i.patient_id = p.patient_id
                          AND i.mrn ILIKE :pattern ESCAPE '!'
                      )
                    ORDER BY full_name, patient_id
                    LIMIT :limit OFFSET :offset"""  # nosec B608 - static column list; bound params
            ),
            {
                "hospital_id": hospital_id,
                "branch_id": branch_id,
                "pattern": pattern,
                "digits": q,
                "limit": limit,
                "offset": offset,
            },
        ).all()
        return [self._to_domain(row) for row in rows]

    def list_duplicates(
        self,
        hospital_id: UUID,
        cnic_hash: bytes,
        name: str,
        branch_id: UUID | None = None,
    ) -> Sequence[Patient]:
        rows = self._session.execute(
            text(
                f"""SELECT {_COLUMNS} FROM ehospital.patients
                    WHERE hospital_id = :hospital_id
                      AND (CAST(:branch_id AS uuid) IS NULL OR branch_id = CAST(:branch_id AS uuid))
                      AND (cnic_search_hash = :digest
                           OR full_name ILIKE :pattern ESCAPE '!')
                    ORDER BY full_name"""  # nosec B608 - static column list; bound params
            ),
            {
                "hospital_id": hospital_id,
                "branch_id": branch_id,
                "digest": cnic_hash,
                "pattern": _like_pattern(name.strip()),
            },
        ).all()
        return [self._to_domain(row) for row in rows]

    def save(self, patient: Patient, *, cnic: str | None = None) -> None:
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                text(
                    """UPDATE ehospital.patients SET
                     status = :status, full_name = :full_name, father_name = :father_name,
                     city = :city, address = :address, guardian_name = :guardian_name,
                     guardian_relation = :guardian_relation, mobile_last4 = :mobile_last4,
                     cnic_last4 = :cnic_last4,
                     cnic_encrypted = CASE WHEN CAST(:cnic AS text) IS NULL THEN cnic_encrypted
                                      ELSE pgp_sym_encrypt(
                           CAST(:cnic AS text), CAST(:key AS text)
                       ) END,
                     cnic_search_hash = CASE WHEN CAST(:cnic AS text) IS NULL THEN cnic_search_hash
                                        ELSE CAST(:digest AS bytea) END,
                     version = :version, updated_at = now(),
                     deceased_at = :deceased_at, deceased_source = :deceased_source
                   WHERE patient_id = :id AND hospital_id = :hospital_id
                     AND version = :expected"""
                ),
                {
                    "id": patient.id,
                    "hospital_id": patient.hospital_id,
                    "status": patient.status.value,
                    "full_name": patient.full_name,
                    "father_name": patient.father_name,
                    "city": patient.city,
                    "address": patient.address,
                    "guardian_name": patient.guardian_name,
                    "guardian_relation": patient.guardian_relation,
                    "mobile_last4": patient.mobile_last4,
                    "cnic_last4": patient.cnic_last4,
                    "cnic": cnic,
                    "key": get_settings().secret_key,
                    "digest": search_hash(cnic) if cnic else None,
                    "version": patient.version,
                    "expected": patient.version - 1,
                    "deceased_at": patient.deceased_at,
                    "deceased_source": patient.deceased_source,
                },
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Patient was modified concurrently; reload and retry")

    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Patient]:
        rows = self._session.execute(
            text(f"SELECT {_COLUMNS} FROM ehospital.patients WHERE hospital_id = :hospital_id"),  # nosec B608 - static column list; bound params
            {"hospital_id": hospital_id},
        ).all()
        return [self._to_domain(row) for row in rows]

    def record_merge(
        self,
        *,
        hospital_id: UUID,
        survivor_id: UUID,
        merged_id: UUID,
        reason: str,
        approved_by: UUID,
    ) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.patient_merges
                   (hospital_id, source_patient_id, target_patient_id, reason, merged_by)
                   VALUES (:hospital_id, :source_patient_id, :target_patient_id, :reason,
                           :merged_by)"""
            ),
            {
                "hospital_id": hospital_id,
                "source_patient_id": merged_id,
                "target_patient_id": survivor_id,
                "reason": reason,
                "merged_by": approved_by,
            },
        )
