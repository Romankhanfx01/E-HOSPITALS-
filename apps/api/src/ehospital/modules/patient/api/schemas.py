"""Request and response schemas for the Patient API."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ConsentResponse(BaseModel):
    treatment: bool
    sms: bool
    whatsapp: bool
    data_sharing: bool
    recorded_on: str
    captured_by: str


class PatientSummary(BaseModel):
    id: UUID
    mrn: str
    full_name: str
    age: str
    gender: str
    father_name: str | None
    mobile_last4: str | None
    status: str
    is_temporary: bool


class PatientResponse(PatientSummary):
    branch_id: UUID
    date_of_birth: date | None
    estimated_age: int | None
    cnic_last4: str | None
    city: str | None
    address: str | None
    guardian_name: str | None
    guardian_relation: str | None
    consents: list[ConsentResponse]
    version: int
    created_at: str | None
    updated_at: str | None
    deceased_at: str | None = None
    deceased_source: str | None = None


class PatientCreateRequest(BaseModel):
    branch_id: UUID
    full_name: str = Field(min_length=1, max_length=180)
    father_name: str | None = Field(default=None, max_length=180)
    date_of_birth: date | None = None
    estimated_age: int | None = Field(default=None, ge=0, le=120)
    gender: str = Field(min_length=1, max_length=10)
    mobile: str | None = Field(default=None, max_length=40)
    cnic: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=500)
    guardian_name: str | None = Field(default=None, max_length=180)
    guardian_cnic: str | None = Field(default=None, max_length=20)
    guardian_relation: str | None = Field(default=None, max_length=60)


class TemporaryPatientCreateRequest(BaseModel):
    branch_id: UUID
    estimated_age: int = Field(ge=0, le=120)
    gender: str = Field(min_length=1, max_length=10)
    distinguishing_notes: str = Field(min_length=1)


class PatientUpdateRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=180)
    father_name: str | None = Field(default=None, max_length=180)
    mobile: str | None = Field(default=None, max_length=40)
    cnic: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=500)
    guardian_name: str | None = Field(default=None, max_length=180)
    guardian_relation: str | None = Field(default=None, max_length=60)
    version: int = Field(ge=1)
    reason: str = Field(min_length=1)


class ConsentRequest(BaseModel):
    treatment: bool
    sms: bool
    whatsapp: bool
    data_sharing: bool
    reason: str | None = None


class DuplicateCheckResponse(BaseModel):
    matches: list[PatientSummary]
    can_register: bool
    reason: str | None


class PatientMergeRequest(BaseModel):
    survivor_id: UUID
    merged_id: UUID
    reason: str = Field(min_length=1)


class BreakGlassRequest(BaseModel):
    reason: str = Field(min_length=1)
    window_minutes: int | None = Field(default=None, ge=1, le=60)


class BreakGlassResponse(BaseModel):
    granted_until: str
    reason: str
    audited: bool


class PatientSearchResponse(BaseModel):
    items: list[PatientSummary]
    total: int
    limit: int
    offset: int


class RecordDeceasedRequest(BaseModel):
    source: str = Field(min_length=1, max_length=160)
    deceased_at: datetime | None = None
    reason: str | None = Field(default=None, max_length=500)


class TimelineEntryResponse(BaseModel):
    occurred_at: str
    action: str
    actor_user_id: UUID | None
    entity_type: str
    entity_id: UUID | None
    reason: str | None
    correlation_id: UUID | None


class PatientTimelineResponse(BaseModel):
    patient_id: UUID
    entries: list[TimelineEntryResponse]
