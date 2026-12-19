"""Patient value objects: MRN, CNIC, status, consent and access records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

MRN_YEAR_MIN = 1000
MRN_YEAR_MAX = 9999
SEQUENCE_DIGITS = 5
CNIC_DIGITS = 13
WEIGHTS: tuple[int, ...] = (3, 1)


def _weighted_check_digit(payload: str) -> int:
    """TBD-06: mod-10 check digit over year + 5-digit sequence + hospital code.

    Digits count as themselves and letters as 10..35, with weights alternating
    3 and 1 from the left. The result is the value that completes the sum to 10.
    """
    total = 0
    for index, char in enumerate(payload):
        if char.isdigit():
            value = ord(char) - ord("0")
        elif char.isalpha():
            value = ord(char.upper()) - ord("A") + 10
        else:
            raise ValueError("MRN payload must contain only letters and digits")
        total += value * WEIGHTS[index % len(WEIGHTS)]
    return (10 - total % 10) % 10


@dataclass(frozen=True, slots=True)
class MRN:
    """Hospital-scoped, non-reusable medical record number: HOSP-YYYY-NNNNNN."""

    value: str

    @classmethod
    def format(cls, hospital_code: str, year: int, sequence: int) -> MRN:
        code = hospital_code.strip().upper()
        if not code.isalnum() or not 2 <= len(code) <= 10:
            raise ValueError("Hospital code must be 2-10 alphanumeric characters")
        if not MRN_YEAR_MIN <= year <= MRN_YEAR_MAX:
            raise ValueError("MRN year must be four digits")
        if not 1 <= sequence <= 10**SEQUENCE_DIGITS - 1:
            raise ValueError("MRN sequence must be a positive five-digit value")
        sequence_part = f"{sequence:0{SEQUENCE_DIGITS}d}"
        check = _weighted_check_digit(f"{year:04d}{sequence_part}{code}")
        return cls(f"{code}-{year:04d}-{sequence_part}{check}")

    @classmethod
    def parse(cls, value: str) -> MRN:
        parts = value.strip().upper().split("-")
        if len(parts) != 3:
            raise ValueError("MRN must be CODE-YYYY-NNNNNN")
        code, year_text, tail = parts
        if len(tail) != SEQUENCE_DIGITS + 1 or not tail.isdigit():
            raise ValueError("MRN sequence must have five digits and a check digit")
        mrn = cls.format(code, int(year_text), int(tail[:SEQUENCE_DIGITS]))
        if mrn.value != f"{code}-{year_text}-{tail}":
            raise ValueError("MRN check digit does not match")
        return mrn

    @property
    def hospital_code(self) -> str:
        return self.value.split("-")[0]

    @property
    def year(self) -> int:
        return int(self.value.split("-")[1])

    @property
    def sequence(self) -> int:
        return int(self.value.split("-")[2][:SEQUENCE_DIGITS])

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class CNIC:
    """Pakistani CNIC. Only the last four digits may be exposed to search results."""

    value: str

    def __post_init__(self) -> None:
        digits = "".join(ch for ch in self.value if ch.isdigit())
        if len(digits) != CNIC_DIGITS:
            raise ValueError("CNIC must be exactly 13 digits")
        object.__setattr__(self, "value", digits)

    @classmethod
    def normalize(cls, value: str) -> CNIC:
        digits = "".join(ch for ch in value if ch.isdigit())
        if len(digits) != CNIC_DIGITS:
            raise ValueError("CNIC must be exactly 13 digits")
        return cls(digits)

    @property
    def formatted(self) -> str:
        return f"{self.value[:5]}-{self.value[5:12]}-{self.value[12]}"

    def masked_last4(self) -> str:
        """The only CNIC fragment stored in the patient row and shown in search."""
        return self.value[-4:]

    def __str__(self) -> str:
        return self.formatted


class PatientStatus(StrEnum):
    ACTIVE = "ACTIVE"
    TEMPORARY = "TEMPORARY"
    MERGED = "MERGED"
    DEACTIVATED = "DEACTIVATED"
    DECEASED = "DECEASED"


@dataclass(frozen=True, slots=True)
class TimelineEntry:
    """One chronological patient history item (derived from the audit trail)."""

    occurred_at: datetime
    action: str
    actor_user_id: UUID | None
    entity_type: str
    entity_id: UUID | None
    reason: str | None = None
    correlation_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ConsentFlags:
    treatment: bool = False
    sms: bool = False
    whatsapp: bool = False
    data_sharing: bool = False

    def validate(self) -> None:
        for name in ("treatment", "sms", "whatsapp", "data_sharing"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"Consent flag {name} must be a boolean")


@dataclass(frozen=True, slots=True)
class Consent:
    id: UUID
    patient_id: UUID
    flags: ConsentFlags
    recorded_on: date
    captured_by: UUID
    reason: str | None = None

    @classmethod
    def record(
        cls,
        *,
        patient_id: UUID,
        flags: ConsentFlags,
        recorded_on: date,
        captured_by: UUID,
        reason: str | None = None,
    ) -> Consent:
        flags.validate()
        return cls(
            id=uuid4(),
            patient_id=patient_id,
            flags=flags,
            recorded_on=recorded_on,
            captured_by=captured_by,
            reason=reason.strip() if reason and reason.strip() else None,
        )


@dataclass(frozen=True, slots=True)
class BreakGlassEvent:
    id: UUID
    hospital_id: UUID
    patient_id: UUID
    actor_user_id: UUID
    reason: str
    window_minutes: int
    expires_at: datetime
    created_at: datetime

    @classmethod
    def open(
        cls,
        *,
        hospital_id: UUID,
        patient_id: UUID,
        actor_user_id: UUID,
        reason: str,
        window_minutes: int,
        now: datetime,
    ) -> BreakGlassEvent:
        if not reason.strip():
            raise ValueError("A reason is required for break-glass access")
        if not 1 <= window_minutes <= 60:
            raise ValueError("Break-glass window must be between 1 and 60 minutes")
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            patient_id=patient_id,
            actor_user_id=actor_user_id,
            reason=reason.strip(),
            window_minutes=window_minutes,
            expires_at=now + timedelta(minutes=window_minutes),
            created_at=now,
        )

    def is_active(self, now: datetime) -> bool:
        if self.created_at.tzinfo is None or now.tzinfo is None:
            raise ValueError("Break-glass timestamps must be timezone-aware")
        return self.created_at <= now < self.expires_at
