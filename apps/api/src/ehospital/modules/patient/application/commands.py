"""Command DTOs for the Patient application layer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from ehospital.modules.patient.domain.value_objects import ConsentFlags


@dataclass(frozen=True, slots=True)
class RegisterPatientCommand:
    branch_id: UUID
    full_name: str
    gender: str
    father_name: str | None = None
    date_of_birth: date | None = None
    estimated_age: int | None = None
    mobile: str | None = None
    cnic: str | None = None
    city: str | None = None
    address: str | None = None
    guardian_name: str | None = None
    guardian_cnic: str | None = None
    guardian_relation: str | None = None


@dataclass(frozen=True, slots=True)
class CreateTemporaryPatientCommand:
    branch_id: UUID
    estimated_age: int
    gender: str
    distinguishing_notes: str


@dataclass(frozen=True, slots=True)
class UpdatePatientCommand:
    patient_id: UUID
    full_name: str
    version: int
    reason: str
    father_name: str | None = None
    mobile: str | None = None
    cnic: str | None = None
    city: str | None = None
    address: str | None = None
    guardian_name: str | None = None
    guardian_relation: str | None = None


@dataclass(frozen=True, slots=True)
class DuplicateCheckCommand:
    patient_id: UUID


@dataclass(frozen=True, slots=True)
class PatientMergeCommand:
    survivor_id: UUID
    merged_id: UUID
    reason: str


@dataclass(frozen=True, slots=True)
class RecordConsentCommand:
    patient_id: UUID
    flags: ConsentFlags
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class OpenBreakGlassCommand:
    patient_id: UUID
    reason: str
    window_minutes: int | None = None


@dataclass(frozen=True, slots=True)
class RecordDeceasedCommand:
    patient_id: UUID
    source: str
    deceased_at: datetime | None = None
    reason: str | None = None
