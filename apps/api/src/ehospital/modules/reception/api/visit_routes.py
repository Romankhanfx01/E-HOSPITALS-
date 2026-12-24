from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from fastapi import APIRouter, Depends

from ehospital.modules.identity.contracts import CurrentUser
from ehospital.modules.organization.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.modules.reception.api.dependencies import require_permissions
from ehospital.modules.reception.api.visit_dependencies import get_visit_service
from ehospital.modules.reception.api.visit_schemas import (
    TokenCreateRequest,
    TokenResponse,
    TokenTransitionRequest,
    VisitCreateRequest,
    VisitResponse,
)
from ehospital.modules.reception.application.visit_service import VisitService
from ehospital.modules.reception.domain.visit import Token, Visit
from ehospital.shared.errors import AppError

router = APIRouter(prefix="/api/v1/reception", tags=["reception"])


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


def _visit(v: Visit) -> VisitResponse:
    return VisitResponse(
        id=v.id,
        visit_no=v.visit_no,
        branch_id=v.branch_id,
        patient_id=v.patient_id,
        department_id=v.department_id,
        appointment_id=v.appointment_id,
        visit_type=v.visit_type,
        status=v.status.value,
        checked_in_at=v.checked_in_at,
        closed_at=v.closed_at,
        version=v.version,
    )


def _token(t: Token) -> TokenResponse:
    return TokenResponse(
        id=t.id,
        visit_id=t.visit_id,
        branch_id=t.branch_id,
        token_no=t.token_no,
        department_id=t.department_id,
        doctor_id=t.doctor_id,
        priority=t.priority,
        status=t.status,
        issued_at=t.issued_at,
        called_at=t.called_at,
        completed_at=t.completed_at,
        version=t.version,
    )


@router.post("/visits", response_model=VisitResponse, status_code=201)
def check_in(
    payload: VisitCreateRequest,
    current: CurrentUser = Depends(require_permissions("reception:visit_manage")),
    service: VisitService = Depends(get_visit_service),
) -> VisitResponse:
    with _map_errors():
        return _visit(service.check_in(actor=current.to_actor(), **payload.model_dump()))


@router.post("/queue/tokens", response_model=TokenResponse, status_code=201)
def issue(
    payload: TokenCreateRequest,
    current: CurrentUser = Depends(require_permissions("reception:queue_manage")),
    service: VisitService = Depends(get_visit_service),
) -> TokenResponse:
    with _map_errors():
        return _token(service.issue_token(actor=current.to_actor(), **payload.model_dump()))


@router.post("/queue/tokens/{token_id}/transition", response_model=TokenResponse)
def transition(
    token_id: UUID,
    payload: TokenTransitionRequest,
    current: CurrentUser = Depends(require_permissions("reception:queue_manage")),
    service: VisitService = Depends(get_visit_service),
) -> TokenResponse:
    with _map_errors():
        return _token(
            service.transition(actor=current.to_actor(), token_id=token_id, status=payload.status)
        )


@router.get("/queue", response_model=list[TokenResponse])
def queue(
    current: CurrentUser = Depends(require_permissions("reception:queue_read")),
    service: VisitService = Depends(get_visit_service),
) -> list[TokenResponse]:
    with _map_errors():
        return [_token(t) for t in service.list_queue(current.to_actor())]
