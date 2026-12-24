from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_db
from ehospital.modules.reception.api.dependencies import require_permissions
from ehospital.shared.correlation import get_correlation_id
from ehospital.shared.errors import AppError
from ehospital.shared.idempotency import (
    IdempotencyConflictError,
    execute_once_bound,
    request_fingerprint,
)
from ehospital.shared.idempotency_store import PgIdempotencyStore

from ..application.commands import CreateOrderCommand
from ..application.service import OrderComposerService
from ..domain.order import OrderLine
from .dependencies import get_order_service
from .schemas import OrderCreateRequest, OrderResponse

router = APIRouter(prefix="/api/v1/orders", tags=["orders"])


@router.post("", response_model=OrderResponse, status_code=201)
def create_order(
    payload: OrderCreateRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    session: Session = Depends(get_db),
    current: CurrentUser = Depends(require_permissions("order:create")),
    service: OrderComposerService = Depends(get_order_service),
) -> OrderResponse:
    try:
        if payload.credit_authorized and "order:credit_override" not in current.permissions:
            raise ValueError("credit override permission is required")

        def create_once() -> str:
            order = service.create(
                CreateOrderCommand(
                    current.hospital_id,
                    current.branch_id,
                    payload.patient_id,
                    payload.encounter_id,
                    payload.kind,
                    tuple(
                        OrderLine(
                            service_id=line.service_id,
                            code="catalogue",
                            name="catalogue",
                            quantity=line.quantity,
                        )
                        for line in payload.lines
                    ),
                    payload.indication,
                    payload.priority,
                    current.user_id,
                    True,  # payment_required is a server policy
                    payload.credit_authorized,
                    payload.override_reason,
                ),
                correlation_id=get_correlation_id(),
            )
            return json.dumps(
                OrderResponse(
                    id=order.id,
                    kind=order.kind,
                    status=order.status.value,
                    payment_status=order.payment_status.value,
                    total_minor=order.total_minor,
                ).model_dump(mode="json")
            )

        # Hash the caller key so the actor-scoped storage key always stays within
        # the 255-character column limit, and bind the key to the exact payload.
        key_digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        storage_key = (
            f"orders:{current.hospital_id}:{current.branch_id}:{current.user_id}:{key_digest}"
        )
        fingerprint = request_fingerprint(payload.model_dump(mode="json"))
        result = execute_once_bound(
            PgIdempotencyStore(session),
            storage_key,
            fingerprint,
            create_once,
        )
        return OrderResponse.model_validate_json(result)
    except IdempotencyConflictError as exc:
        raise AppError("CONFLICT", str(exc), 409) from exc
    except RuntimeError as exc:
        raise AppError("CONFLICT", str(exc), 409) from exc
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", str(exc), 422) from exc
