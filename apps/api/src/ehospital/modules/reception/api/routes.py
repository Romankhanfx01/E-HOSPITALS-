"""Appointment HTTP routes for reception."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from ehospital.modules.identity.contracts import CurrentUser
from ehospital.modules.organization.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.modules.reception.api.dependencies import (
    get_appointment_service,
    require_permissions,
)
from ehospital.modules.reception.api.schemas import (
    AppointmentActionRequest,
    AppointmentCreateRequest,
    AppointmentListResponse,
    AppointmentRescheduleRequest,
    AppointmentResponse,
)
from ehospital.modules.reception.application.commands import (
    BookAppointmentCommand,
    CancelAppointmentCommand,
    NoShowAppointmentCommand,
    RescheduleAppointmentCommand,
)
from ehospital.modules.reception.application.service import AppointmentService
from ehospital.modules.reception.domain.appointment import Appointment
from ehospital.shared.errors import AppError

router = APIRouter(prefix="/api/v1/reception/appointments", tags=["reception"])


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


def _response(a: Appointment) -> AppointmentResponse:
    return AppointmentResponse.model_validate(a, from_attributes=True)


@router.post(
    "", response_model=AppointmentResponse, status_code=201, operation_id="book_appointment"
)
def book_appointment(
    payload: AppointmentCreateRequest,
    current: CurrentUser = Depends(require_permissions("reception:appointment_manage")),
    service: AppointmentService = Depends(get_appointment_service),
) -> AppointmentResponse:
    with _map_errors():
        return _response(
            service.book(BookAppointmentCommand(**payload.model_dump()), current.to_actor())
        )


@router.get("", response_model=AppointmentListResponse, operation_id="list_appointments")
def list_appointments(
    from_at: datetime | None = Query(default=None),
    to_at: datetime | None = Query(default=None),
    current: CurrentUser = Depends(require_permissions("reception:appointment_manage")),
    service: AppointmentService = Depends(get_appointment_service),
) -> AppointmentListResponse:
    with _map_errors():
        items = service.list(current.to_actor(), from_at=from_at, to_at=to_at)
        return AppointmentListResponse(
            items=[_response(a) for a in items], total=len(items), from_at=from_at, to_at=to_at
        )


@router.post(
    "/{appointment_id}/cancel",
    response_model=AppointmentResponse,
    operation_id="cancel_appointment",
)
def cancel_appointment(
    appointment_id: UUID,
    payload: AppointmentActionRequest,
    current: CurrentUser = Depends(require_permissions("reception:appointment_manage")),
    service: AppointmentService = Depends(get_appointment_service),
) -> AppointmentResponse:
    with _map_errors():
        return _response(
            service.cancel(
                CancelAppointmentCommand(appointment_id, payload.reason), current.to_actor()
            )
        )


@router.post(
    "/{appointment_id}/no-show",
    response_model=AppointmentResponse,
    operation_id="mark_appointment_no_show",
)
def mark_no_show(
    appointment_id: UUID,
    payload: AppointmentActionRequest,
    current: CurrentUser = Depends(require_permissions("reception:appointment_manage")),
    service: AppointmentService = Depends(get_appointment_service),
) -> AppointmentResponse:
    with _map_errors():
        return _response(
            service.no_show(
                NoShowAppointmentCommand(appointment_id, payload.reason), current.to_actor()
            )
        )


@router.post(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
    operation_id="reschedule_appointment",
)
def reschedule_appointment(
    appointment_id: UUID,
    payload: AppointmentRescheduleRequest,
    current: CurrentUser = Depends(require_permissions("reception:appointment_manage")),
    service: AppointmentService = Depends(get_appointment_service),
) -> AppointmentResponse:
    with _map_errors():
        return _response(
            service.reschedule(
                RescheduleAppointmentCommand(
                    appointment_id, payload.scheduled_at, payload.schedule_id, payload.reason
                ),
                current.to_actor(),
            )
        )
