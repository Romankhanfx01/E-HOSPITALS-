from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from fastapi import APIRouter, Depends

from ehospital.modules.identity.contracts import CurrentUser
from ehospital.modules.organization.application.errors import ConflictError
from ehospital.modules.reception.api.dependencies import require_permissions
from ehospital.shared.errors import AppError

from ..application.service import ConsultationService, PrescriptionService
from ..domain.prescription import PrescriptionItem
from .consultation_schemas import (
    AddendumCreateRequest,
    AddendumResponse,
    ConsultationCreateRequest,
    ConsultationResponse,
    ConsultationUpdateRequest,
    DiagnosisCreateRequest,
    DiagnosisResponse,
    VitalCreateRequest,
    VitalResponse,
    addendum_response,
    consultation_response,
    diagnosis_response,
    vital_response,
)
from .dependencies import get_consultation_service, get_prescription_service
from .schemas import PrescriptionCreateRequest, PrescriptionResponse, response

router = APIRouter(prefix="/api/v1/clinical", tags=["clinical"])
consultations = APIRouter(prefix="/consultations", tags=["clinical"])


@contextmanager
def errors() -> Iterator[None]:
    try:
        yield
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", str(exc), 422) from exc
    except Exception as exc:
        from ehospital.modules.organization.application.errors import (
            AuthorizationError,
            NotFoundError,
        )

        if isinstance(exc, AuthorizationError):
            raise AppError("FORBIDDEN", str(exc), 403) from exc
        if isinstance(exc, NotFoundError):
            raise AppError("NOT_FOUND", str(exc), 404) from exc
        if isinstance(exc, ConflictError):
            raise AppError("CONFLICT", str(exc), 409) from exc
        raise


@consultations.get("", response_model=list[ConsultationResponse])
def list_consultations(
    current: CurrentUser = Depends(require_permissions("clinical:consultation_view")),
    service: ConsultationService = Depends(get_consultation_service),
) -> list[ConsultationResponse]:
    with errors():
        return [consultation_response(value) for value in service.worklist(current.to_actor())]


@consultations.post("", response_model=ConsultationResponse, status_code=201)
def create_consultation(
    payload: ConsultationCreateRequest,
    current: CurrentUser = Depends(require_permissions("clinical:consultation_manage")),
    service: ConsultationService = Depends(get_consultation_service),
) -> ConsultationResponse:
    with errors():
        return consultation_response(
            service.create(payload.visit_id, payload.doctor_id, current.to_actor())
        )


@consultations.patch("/{consultation_id}", response_model=ConsultationResponse)
def update_consultation_draft(
    consultation_id: UUID,
    payload: ConsultationUpdateRequest,
    current: CurrentUser = Depends(require_permissions("clinical:consultation_manage")),
    service: ConsultationService = Depends(get_consultation_service),
) -> ConsultationResponse:
    with errors():
        return consultation_response(
            service.update_draft(
                consultation_id=consultation_id,
                note_text=payload.note_text,
                assessment=payload.assessment,
                plan=payload.plan,
                expected_version=payload.expected_version,
                actor=current.to_actor(),
            )
        )


@consultations.post("/{consultation_id}/vitals", response_model=VitalResponse, status_code=201)
def add_vital(
    consultation_id: UUID,
    payload: VitalCreateRequest,
    current: CurrentUser = Depends(require_permissions("clinical:consultation_manage")),
    service: ConsultationService = Depends(get_consultation_service),
) -> VitalResponse:
    with errors():
        return vital_response(
            service.add_vital(
                consultation_id,
                payload.vital_type,
                payload.value_numeric,
                payload.value_text,
                payload.unit,
                payload.measured_at,
                current.to_actor(),
            )
        )


@consultations.post(
    "/{consultation_id}/diagnoses", response_model=DiagnosisResponse, status_code=201
)
def add_diagnosis(
    consultation_id: UUID,
    payload: DiagnosisCreateRequest,
    current: CurrentUser = Depends(require_permissions("clinical:consultation_manage")),
    service: ConsultationService = Depends(get_consultation_service),
) -> DiagnosisResponse:
    with errors():
        return diagnosis_response(
            service.add_diagnosis(
                consultation_id,
                payload.code,
                payload.description,
                payload.is_primary,
                current.to_actor(),
            )
        )


@consultations.post("/{consultation_id}/finalize", response_model=ConsultationResponse)
def finalize_consultation(
    consultation_id: UUID,
    current: CurrentUser = Depends(require_permissions("clinical:consultation_finalize")),
    service: ConsultationService = Depends(get_consultation_service),
) -> ConsultationResponse:
    with errors():
        return consultation_response(service.finalize(consultation_id, current.to_actor()))


@consultations.post("/{consultation_id}/addenda", response_model=AddendumResponse, status_code=201)
def add_addendum(
    consultation_id: UUID,
    payload: AddendumCreateRequest,
    current: CurrentUser = Depends(require_permissions("clinical:consultation_addendum")),
    service: ConsultationService = Depends(get_consultation_service),
) -> AddendumResponse:
    with errors():
        return addendum_response(
            service.add_addendum(consultation_id, payload.reason, payload.text, current.to_actor())
        )


router.include_router(consultations)


@router.post("/prescriptions", response_model=PrescriptionResponse, status_code=201)
def create_prescription(
    payload: PrescriptionCreateRequest,
    current: CurrentUser = Depends(require_permissions("clinical:prescription_create")),
    service: PrescriptionService = Depends(get_prescription_service),
) -> PrescriptionResponse:
    with errors():
        items = tuple(
            PrescriptionItem.create(**item.model_dump(), active_ingredient="")
            for item in payload.items
        )
        return response(
            service.create(
                actor=current.to_actor(),
                consultation_id=payload.consultation_id,
                patient_id=payload.patient_id,
                prescriber_id=payload.prescriber_id,
                valid_from=payload.valid_from,
                valid_until=payload.valid_until,
                items=items,
            )
        )


@router.post("/prescriptions/{prescription_id}/finalize", response_model=PrescriptionResponse)
def finalize_prescription(
    prescription_id: UUID,
    current: CurrentUser = Depends(require_permissions("clinical:prescription_finalize")),
    service: PrescriptionService = Depends(get_prescription_service),
) -> PrescriptionResponse:
    with errors():
        return response(service.finalize(actor=current.to_actor(), prescription_id=prescription_id))
