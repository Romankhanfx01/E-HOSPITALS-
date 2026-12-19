"""Patient HTTP routes (REC-001..REC-008).

All endpoints require a bearer token and are scoped to the caller's hospital.
Permissions are checked server-side in ``require_permissions``.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from ehospital.modules.identity.contracts import CurrentUser
from ehospital.modules.patient.api.dependencies import (
    get_access_service,
    get_consent_service,
    get_patient_service,
    require_permissions,
)
from ehospital.modules.patient.api.schemas import (
    BreakGlassRequest,
    BreakGlassResponse,
    ConsentRequest,
    ConsentResponse,
    DuplicateCheckResponse,
    PatientCreateRequest,
    PatientMergeRequest,
    PatientResponse,
    PatientSearchResponse,
    PatientSummary,
    PatientTimelineResponse,
    PatientUpdateRequest,
    RecordDeceasedRequest,
    TemporaryPatientCreateRequest,
    TimelineEntryResponse,
)
from ehospital.modules.patient.application.commands import (
    CreateTemporaryPatientCommand,
    DuplicateCheckCommand,
    OpenBreakGlassCommand,
    PatientMergeCommand,
    RecordConsentCommand,
    RecordDeceasedCommand,
    RegisterPatientCommand,
    UpdatePatientCommand,
)
from ehospital.modules.patient.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.modules.patient.application.services.access_service import PatientAccessService
from ehospital.modules.patient.application.services.consent_service import ConsentService
from ehospital.modules.patient.application.services.patient_service import PatientService
from ehospital.modules.patient.domain.patient import Patient
from ehospital.modules.patient.domain.value_objects import (
    Consent,
    ConsentFlags,
    TimelineEntry,
)
from ehospital.shared.errors import AppError

router = APIRouter(prefix="/api/v1/patients", tags=["patients"])


@contextmanager
def _map_errors() -> Iterator[None]:
    try:
        yield
    except AuthorizationError as exc:
        raise AppError("FORBIDDEN", str(exc), status_code=403) from exc
    except NotFoundError as exc:
        raise AppError("NOT_FOUND", str(exc), status_code=404) from exc
    except ConflictError as exc:
        raise AppError("CONFLICT", str(exc), status_code=409) from exc
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", str(exc), status_code=422) from exc


def _summary(patient: Patient) -> PatientSummary:
    return PatientSummary(
        id=patient.id,
        mrn=patient.mrn.value,
        full_name=patient.full_name,
        age=patient.display_age(),
        gender=patient.gender,
        father_name=patient.father_name,
        mobile_last4=patient.mobile_last4,
        status=patient.status.value,
        is_temporary=patient.is_temporary,
    )


def _consent(entry: Consent) -> ConsentResponse:
    return ConsentResponse(
        treatment=entry.flags.treatment,
        sms=entry.flags.sms,
        whatsapp=entry.flags.whatsapp,
        data_sharing=entry.flags.data_sharing,
        recorded_on=entry.recorded_on.isoformat(),
        captured_by=str(entry.captured_by),
    )


def _response(patient: Patient, consents: Sequence[Consent]) -> PatientResponse:
    return PatientResponse(
        **_summary(patient).model_dump(),
        branch_id=patient.branch_id,
        date_of_birth=patient.date_of_birth,
        estimated_age=patient.estimated_age,
        cnic_last4=patient.cnic_last4,
        city=patient.city,
        address=patient.address,
        guardian_name=patient.guardian_name,
        guardian_relation=patient.guardian_relation,
        consents=[_consent(entry) for entry in consents],
        version=patient.version,
        created_at=None,
        updated_at=None,
        deceased_at=patient.deceased_at.isoformat() if patient.deceased_at else None,
        deceased_source=patient.deceased_source,
    )


def _timeline(entry: TimelineEntry) -> TimelineEntryResponse:
    return TimelineEntryResponse(
        occurred_at=entry.occurred_at.isoformat(),
        action=entry.action,
        actor_user_id=entry.actor_user_id,
        entity_type=entry.entity_type,
        entity_id=entry.entity_id,
        reason=entry.reason,
        correlation_id=entry.correlation_id,
    )


@router.get("/search", response_model=PatientSearchResponse, operation_id="search_patients")
def search_patients(
    q: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(require_permissions("patient:read")),
    service: PatientService = Depends(get_patient_service),
) -> PatientSearchResponse:
    with _map_errors():
        items = service.search(current.to_actor(), q, limit, offset)
        return PatientSearchResponse(
            items=[_summary(row) for row in items],
            total=len(items),
            limit=limit,
            offset=offset,
        )


@router.post("/", response_model=PatientResponse, status_code=201, operation_id="register_patient")
def register_patient(
    payload: PatientCreateRequest,
    current: CurrentUser = Depends(require_permissions("patient:write")),
    service: PatientService = Depends(get_patient_service),
) -> PatientResponse:
    with _map_errors():
        payload_data = payload.model_dump()
        dob = payload_data.get("date_of_birth")
        patient = service.register(
            RegisterPatientCommand(
                branch_id=payload.branch_id,
                full_name=payload.full_name,
                gender=payload.gender,
                father_name=payload.father_name,
                date_of_birth=dob if isinstance(dob, date) else None,
                estimated_age=payload.estimated_age,
                mobile=payload.mobile,
                cnic=payload.cnic,
                city=payload.city,
                address=payload.address,
                guardian_name=payload.guardian_name,
                guardian_cnic=payload.guardian_cnic,
                guardian_relation=payload.guardian_relation,
            ),
            current.to_actor(),
        )
        return _response(patient, ())


@router.post(
    "/temporary",
    response_model=PatientResponse,
    status_code=201,
    operation_id="create_temporary_patient",
)
def create_temporary_patient(
    payload: TemporaryPatientCreateRequest,
    current: CurrentUser = Depends(require_permissions("patient:emergency")),
    service: PatientService = Depends(get_patient_service),
) -> PatientResponse:
    with _map_errors():
        patient = service.create_temporary(
            CreateTemporaryPatientCommand(
                branch_id=payload.branch_id,
                estimated_age=payload.estimated_age,
                gender=payload.gender,
                distinguishing_notes=payload.distinguishing_notes,
            ),
            current.to_actor(),
        )
        return _response(patient, ())


@router.post("/merge", response_model=PatientResponse, operation_id="merge_patients")
def merge_patients(
    payload: PatientMergeRequest,
    current: CurrentUser = Depends(require_permissions("patient:merge", "organization:manage")),
    service: PatientService = Depends(get_patient_service),
    consents: ConsentService = Depends(get_consent_service),
) -> PatientResponse:
    with _map_errors():
        actor = current.to_actor()
        patient = service.merge(
            PatientMergeCommand(
                survivor_id=payload.survivor_id,
                merged_id=payload.merged_id,
                reason=payload.reason,
            ),
            actor,
        )
        return _response(patient, consents.list_for_patient(patient.id, actor))


@router.get(
    "/{patient_id}/duplicates",
    response_model=DuplicateCheckResponse,
    operation_id="check_duplicates",
)
def check_duplicates(
    patient_id: UUID,
    current: CurrentUser = Depends(require_permissions("patient:read")),
    service: PatientService = Depends(get_patient_service),
) -> DuplicateCheckResponse:
    with _map_errors():
        matches, can_register = service.check_duplicates(
            DuplicateCheckCommand(patient_id=patient_id), current.to_actor()
        )
        return DuplicateCheckResponse(
            matches=[_summary(row) for row in matches],
            can_register=can_register,
            reason=None if can_register else "A possible duplicate exists",
        )


@router.post(
    "/{patient_id}/consents", response_model=PatientResponse, operation_id="record_consent"
)
def record_consent(
    patient_id: UUID,
    payload: ConsentRequest,
    current: CurrentUser = Depends(require_permissions("patient:write")),
    service: ConsentService = Depends(get_consent_service),
    patients: PatientService = Depends(get_patient_service),
) -> PatientResponse:
    with _map_errors():
        actor = current.to_actor()
        service.record(
            RecordConsentCommand(
                patient_id=patient_id,
                flags=ConsentFlags(
                    treatment=payload.treatment,
                    sms=payload.sms,
                    whatsapp=payload.whatsapp,
                    data_sharing=payload.data_sharing,
                ),
                reason=payload.reason,
            ),
            actor,
        )
        patient = patients.get(actor, patient_id)
        return _response(patient, service.list_for_patient(patient_id, actor))


@router.post(
    "/{patient_id}/break-glass",
    response_model=BreakGlassResponse,
    operation_id="open_break_glass",
)
def open_break_glass(
    patient_id: UUID,
    payload: BreakGlassRequest,
    current: CurrentUser = Depends(require_permissions("patient:break_glass")),
    service: PatientAccessService = Depends(get_access_service),
) -> BreakGlassResponse:
    with _map_errors():
        actor = current.to_actor()
        command = OpenBreakGlassCommand(
            patient_id=patient_id,
            reason=payload.reason,
            window_minutes=payload.window_minutes,
        )
        service.assert_can_view(
            command.patient_id,
            actor,
            command.reason,
            window_minutes=command.window_minutes,
        )
        window = service.active_window(patient_id, actor)
        if window is None:
            raise AppError("FORBIDDEN", "Break-glass window could not be granted", status_code=403)
        return BreakGlassResponse(
            granted_until=window.expires_at.isoformat(),
            reason=window.reason,
            audited=True,
        )


@router.post(
    "/{patient_id}/deceased",
    response_model=PatientResponse,
    operation_id="record_patient_deceased",
)
def record_patient_deceased(
    patient_id: UUID,
    payload: RecordDeceasedRequest,
    current: CurrentUser = Depends(require_permissions("patient:write")),
    service: PatientService = Depends(get_patient_service),
    consents: ConsentService = Depends(get_consent_service),
) -> PatientResponse:
    """REC-007: record death date/source; blocks new appointments and orders."""
    with _map_errors():
        actor = current.to_actor()
        patient = service.record_deceased(
            RecordDeceasedCommand(
                patient_id=patient_id,
                source=payload.source,
                deceased_at=payload.deceased_at,
                reason=payload.reason,
            ),
            actor,
        )
        return _response(patient, consents.list_for_patient(patient_id, actor))


@router.get(
    "/{patient_id}/timeline",
    response_model=PatientTimelineResponse,
    operation_id="get_patient_timeline",
)
def get_patient_timeline(
    patient_id: UUID,
    current: CurrentUser = Depends(require_permissions("patient:read")),
    service: PatientService = Depends(get_patient_service),
) -> PatientTimelineResponse:
    with _map_errors():
        entries = service.list_timeline(current.to_actor(), patient_id)
        return PatientTimelineResponse(
            patient_id=patient_id,
            entries=[_timeline(entry) for entry in entries],
        )


@router.get("/{patient_id}", response_model=PatientResponse, operation_id="get_patient")
def get_patient(
    patient_id: UUID,
    current: CurrentUser = Depends(require_permissions("patient:read")),
    service: PatientService = Depends(get_patient_service),
    consents: ConsentService = Depends(get_consent_service),
) -> PatientResponse:
    with _map_errors():
        actor = current.to_actor()
        patient = service.get(actor, patient_id)
        return _response(patient, consents.list_for_patient(patient_id, actor))


@router.patch("/{patient_id}", response_model=PatientResponse, operation_id="update_patient")
def update_patient(
    patient_id: UUID,
    payload: PatientUpdateRequest,
    current: CurrentUser = Depends(require_permissions("patient:write")),
    service: PatientService = Depends(get_patient_service),
    consents: ConsentService = Depends(get_consent_service),
) -> PatientResponse:
    with _map_errors():
        actor = current.to_actor()
        patient = service.update(
            UpdatePatientCommand(
                patient_id=patient_id,
                full_name=payload.full_name,
                father_name=payload.father_name,
                mobile=payload.mobile,
                cnic=payload.cnic,
                city=payload.city,
                address=payload.address,
                guardian_name=payload.guardian_name,
                guardian_relation=payload.guardian_relation,
                version=payload.version,
                reason=payload.reason,
            ),
            actor,
        )
        return _response(patient, consents.list_for_patient(patient_id, actor))
