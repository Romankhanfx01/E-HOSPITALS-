"""Patient aggregate. Pure Python: no framework, transport or persistence imports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID, uuid4

from ehospital.modules.patient.domain.value_objects import MRN, PatientStatus

MINOR_AGE = 18
MAX_AGE = 120
MAX_NAME_LENGTH = 180
MAX_GENDER_LENGTH = 10


def _age_years(born: date, on_date: date) -> int:
    return on_date.year - born.year - ((on_date.month, on_date.day) < (born.month, born.day))


@dataclass(frozen=True, slots=True)
class Patient:
    """Tenant-scoped patient identity. Every change returns a new version."""

    id: UUID
    hospital_id: UUID
    branch_id: UUID
    mrn: MRN
    status: PatientStatus
    full_name: str
    father_name: str | None
    date_of_birth: date | None
    estimated_age: int | None
    gender: str
    mobile_last4: str | None
    cnic_last4: str | None
    is_temporary: bool
    temporary_notes: str | None
    guardian_name: str | None
    guardian_cnic_last4: str | None
    guardian_relation: str | None
    version: int
    city: str | None = None
    address: str | None = None
    deceased_at: datetime | None = None
    deceased_source: str | None = None

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        mrn: MRN,
        full_name: str,
        gender: str,
        status: PatientStatus = PatientStatus.ACTIVE,
        father_name: str | None = None,
        date_of_birth: date | None = None,
        estimated_age: int | None = None,
        mobile_last4: str | None = None,
        cnic_last4: str | None = None,
        city: str | None = None,
        address: str | None = None,
        is_temporary: bool = False,
        temporary_notes: str | None = None,
        guardian_name: str | None = None,
        guardian_cnic_last4: str | None = None,
        guardian_relation: str | None = None,
    ) -> Patient:
        name = full_name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            raise ValueError("Patient full_name is required and at most 180 characters")
        sex = gender.strip().upper()
        if not sex or len(sex) > MAX_GENDER_LENGTH:
            raise ValueError("Patient gender is required and at most 10 characters")
        if date_of_birth is not None and date_of_birth > date.today():
            raise ValueError("Date of birth cannot be in the future")
        if estimated_age is not None and not 0 <= estimated_age <= MAX_AGE:
            raise ValueError("Estimated age must be between 0 and 120")
        if date_of_birth is None and not (estimated_age is not None and is_temporary):
            raise ValueError(
                "Date of birth is required unless a temporary patient has an estimated age"
            )
        if guardian_cnic_last4 is not None and len(guardian_cnic_last4) != 4:
            raise ValueError("Guardian CNIC last four digits must be exactly four characters")

        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            branch_id=branch_id,
            mrn=mrn,
            status=status,
            full_name=name,
            father_name=father_name.strip() if father_name and father_name.strip() else None,
            date_of_birth=date_of_birth,
            estimated_age=estimated_age,
            gender=sex,
            mobile_last4=mobile_last4,
            cnic_last4=cnic_last4,
            is_temporary=is_temporary,
            temporary_notes=temporary_notes.strip() if temporary_notes else None,
            guardian_name=guardian_name.strip()
            if guardian_name and guardian_name.strip()
            else None,
            guardian_cnic_last4=guardian_cnic_last4,
            guardian_relation=guardian_relation.strip()
            if guardian_relation and guardian_relation.strip()
            else None,
            version=1,
            city=city.strip() if city and city.strip() else None,
            address=address.strip() if address and address.strip() else None,
        )

    @property
    def is_minor(self) -> bool:
        if self.date_of_birth is not None:
            return _age_years(self.date_of_birth, date.today()) < MINOR_AGE
        if self.estimated_age is not None:
            return self.estimated_age < MINOR_AGE
        return False

    def display_age(self, on_date: date | None = None) -> str:
        """Render an age without ever exposing a full date of birth in list results."""
        reference = on_date or date.today()
        if self.date_of_birth is not None:
            return f"{_age_years(self.date_of_birth, reference)} years"
        if self.estimated_age is not None:
            return f"~{self.estimated_age} years"
        return "Unknown"

    def with_demographics(
        self,
        *,
        full_name: str,
        father_name: str | None,
        mobile_last4: str | None,
        cnic_last4: str | None,
        city: str | None,
        address: str | None,
        guardian_name: str | None,
        guardian_relation: str | None,
    ) -> Patient:
        name = full_name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            raise ValueError("Patient full_name is required and at most 180 characters")
        return Patient(
            id=self.id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            mrn=self.mrn,
            status=self.status,
            full_name=name,
            father_name=father_name.strip() if father_name and father_name.strip() else None,
            date_of_birth=self.date_of_birth,
            estimated_age=self.estimated_age,
            gender=self.gender,
            mobile_last4=mobile_last4,
            cnic_last4=cnic_last4,
            is_temporary=self.is_temporary,
            temporary_notes=self.temporary_notes,
            guardian_name=guardian_name.strip()
            if guardian_name and guardian_name.strip()
            else None,
            guardian_cnic_last4=self.guardian_cnic_last4,
            guardian_relation=guardian_relation.strip()
            if guardian_relation and guardian_relation.strip()
            else None,
            version=self.version + 1,
            city=city.strip() if city and city.strip() else None,
            address=address.strip() if address and address.strip() else None,
            deceased_at=self.deceased_at,
            deceased_source=self.deceased_source,
        )

    def mark_merged(self) -> Patient:
        """Close this MRN after a governed merge; its alias stays resolvable."""
        return Patient(
            id=self.id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            mrn=self.mrn,
            status=PatientStatus.MERGED,
            full_name=self.full_name,
            father_name=self.father_name,
            date_of_birth=self.date_of_birth,
            estimated_age=self.estimated_age,
            gender=self.gender,
            mobile_last4=self.mobile_last4,
            cnic_last4=self.cnic_last4,
            is_temporary=self.is_temporary,
            temporary_notes=self.temporary_notes,
            guardian_name=self.guardian_name,
            guardian_cnic_last4=self.guardian_cnic_last4,
            guardian_relation=self.guardian_relation,
            version=self.version + 1,
            city=self.city,
            address=self.address,
            deceased_at=self.deceased_at,
            deceased_source=self.deceased_source,
        )

    def bumped(self) -> Patient:
        """Record a non-demographic change (such as a merge) on the survivor."""
        return Patient(
            id=self.id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            mrn=self.mrn,
            status=self.status,
            full_name=self.full_name,
            father_name=self.father_name,
            date_of_birth=self.date_of_birth,
            estimated_age=self.estimated_age,
            gender=self.gender,
            mobile_last4=self.mobile_last4,
            cnic_last4=self.cnic_last4,
            is_temporary=self.is_temporary,
            temporary_notes=self.temporary_notes,
            guardian_name=self.guardian_name,
            guardian_cnic_last4=self.guardian_cnic_last4,
            guardian_relation=self.guardian_relation,
            version=self.version + 1,
            city=self.city,
            address=self.address,
            deceased_at=self.deceased_at,
            deceased_source=self.deceased_source,
        )

    def mark_deceased(self, *, deceased_at: datetime, source: str) -> Patient:
        """REC-007: record death date and source; the MRN is not reused."""
        if self.status is PatientStatus.MERGED:
            raise ValueError("A merged patient record cannot be marked deceased")
        if self.status is PatientStatus.DECEASED or self.deceased_at is not None:
            raise ValueError("Patient is already recorded as deceased")
        cleaned_source = source.strip()
        if not cleaned_source or len(cleaned_source) > 160:
            raise ValueError("Deceased source is required and at most 160 characters")
        if deceased_at.tzinfo is None:
            raise ValueError("Deceased timestamp must be timezone-aware")
        return Patient(
            id=self.id,
            hospital_id=self.hospital_id,
            branch_id=self.branch_id,
            mrn=self.mrn,
            status=PatientStatus.DECEASED,
            full_name=self.full_name,
            father_name=self.father_name,
            date_of_birth=self.date_of_birth,
            estimated_age=self.estimated_age,
            gender=self.gender,
            mobile_last4=self.mobile_last4,
            cnic_last4=self.cnic_last4,
            is_temporary=self.is_temporary,
            temporary_notes=self.temporary_notes,
            guardian_name=self.guardian_name,
            guardian_cnic_last4=self.guardian_cnic_last4,
            guardian_relation=self.guardian_relation,
            version=self.version + 1,
            city=self.city,
            address=self.address,
            deceased_at=deceased_at,
            deceased_source=cleaned_source,
        )

    def ensure_accepts_new_care(self) -> None:
        """REC-007 guard called before creating appointments or clinical orders."""
        if self.status is PatientStatus.DECEASED or self.deceased_at is not None:
            raise ValueError("Deceased patients cannot receive new appointments or orders")
