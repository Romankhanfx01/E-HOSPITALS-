"""HTTP API for Phase 6.1 charge capture (BIL-001)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_db
from ehospital.modules.organization.api.dependencies import require_permissions

from .application import BillingService
from .infrastructure import PostgresBillingRepository

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])


def _svc(db: Session) -> BillingService:
    return BillingService(PostgresBillingRepository(db))


class IngestRequest(BaseModel):
    branch_id: UUID | None = None
    patient_id: UUID | None = None
    source_module: str = Field(min_length=1, max_length=64)
    source_aggregate_id: UUID | None = None
    event_type: str = Field(min_length=1, max_length=128)
    amount_minor: int = Field(default=0, ge=0)
    currency: str = Field(default="PKR", min_length=1, max_length=8)
    idempotency_key: str = Field(min_length=1, max_length=120)


class MarkBilledRequest(BaseModel):
    invoice_id: UUID
    expected_version: int = Field(ge=1)


class VoidRequest(BaseModel):
    expected_version: int = Field(ge=1)


class ListQuery(BaseModel):
    branch_id: UUID | None = None
    status: str | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=50, ge=1, le=200)


@router.get("/charges")
def list_charges(
    q: ListQuery = Depends(),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    branch_id = q.branch_id or user.branch_id
    items, total = _svc(db).list_events(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        status=q.status,
        offset=q.offset,
        limit=q.limit,
    )
    return {"items": items, "total": total}


@router.post("/charges", status_code=201)
def ingest_charge(
    body: IngestRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    branch_id = body.branch_id or user.branch_id
    return _svc(db).ingest(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        patient_id=body.patient_id,
        source_module=body.source_module,
        source_aggregate_id=body.source_aggregate_id,
        event_type=body.event_type,
        amount_minor=body.amount_minor,
        currency=body.currency,
        idempotency_key=body.idempotency_key,
        actor=user.user_id,
    )


@router.get("/charges/{charge_event_id}")
def get_charge(
    charge_event_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    item = _svc(db).get_event(charge_event_id, hospital_id=user.hospital_id)
    if item is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="charge event not found")
    return item


@router.post("/charges/{charge_event_id}/bill")
def bill_charge(
    charge_event_id: UUID,
    body: MarkBilledRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).mark_billed(
        charge_event_id,
        hospital_id=user.hospital_id,
        invoice_id=body.invoice_id,
        expected_version=body.expected_version,
        actor=user.user_id,
    )


@router.delete("/charges/{charge_event_id}")
def void_charge(
    charge_event_id: UUID,
    body: VoidRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).void_event(
        charge_event_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
    )


class CreateInvoiceRequest(BaseModel):
    branch_id: UUID | None = None
    patient_id: UUID | None = None
    invoice_type: str = Field(default="CONSOLIDATED", pattern="^(CONSOLIDATED|DEPARTMENT)$")
    currency: str = Field(default="PKR", min_length=1, max_length=8)


class AddItemRequest(BaseModel):
    charge_event_id: UUID | None = None
    description: str = Field(min_length=1, max_length=255)
    quantity: int = Field(default=1, ge=1)
    unit_price_minor: int = Field(default=0, ge=0)
    amount_minor: int = Field(default=0, ge=0)
    tax_minor: int = Field(default=0, ge=0)


class IssueRequest(BaseModel):
    expected_version: int = Field(ge=1)


@router.post("/invoices", status_code=201)
def create_invoice(
    body: CreateInvoiceRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    branch_id = body.branch_id or user.branch_id
    return _svc(db).create_invoice(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        patient_id=body.patient_id,
        invoice_type=body.invoice_type,
        currency=body.currency,
        actor=user.user_id,
    )


@router.get("/invoices")
def list_invoices(
    branch_id: UUID | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    bid = branch_id or user.branch_id
    items, total = _svc(db).list_invoices(
        hospital_id=user.hospital_id,
        branch_id=bid,
        status=status,
        offset=offset,
        limit=limit,
    )
    return {"items": items, "total": total}


@router.get("/invoices/{invoice_id}")
def get_invoice(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    item = _svc(db).get_invoice(invoice_id, hospital_id=user.hospital_id)
    if item is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="invoice not found")
    return item


@router.post("/invoices/{invoice_id}/items", status_code=201)
def add_invoice_item(
    invoice_id: UUID,
    body: AddItemRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).add_invoice_item(
        invoice_id=invoice_id,
        charge_event_id=body.charge_event_id,
        description=body.description,
        quantity=body.quantity,
        unit_price_minor=body.unit_price_minor,
        amount_minor=body.amount_minor,
        tax_minor=body.tax_minor,
    )


@router.post("/invoices/{invoice_id}/issue")
def issue_invoice(
    invoice_id: UUID,
    body: IssueRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).issue_invoice(
        invoice_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
    )


@router.delete("/invoices/{invoice_id}")
def void_invoice(
    invoice_id: UUID,
    body: VoidRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).void_invoice(
        invoice_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
    )


class CreatePaymentRequest(BaseModel):
    branch_id: UUID | None = None
    invoice_id: UUID | None = None
    patient_id: UUID | None = None
    amount_minor: int = Field(ge=1)
    payment_method: str = Field(default="CASH", pattern="^(CASH|CARD|BANK_TRANSFER|ADVANCE|REFUND)$")
    payment_type: str = Field(default="PAYMENT", pattern="^(PAYMENT|ADVANCE|REFUND)$")
    status: str = Field(default="COMPLETED", pattern="^(PENDING|COMPLETED|FAILED|REFUNDED)$")
    reference_no: str | None = None
    currency: str = Field(default="PKR", min_length=1, max_length=8)
    idempotency_key: str | None = None


class CreateAdvanceRequest(BaseModel):
    branch_id: UUID | None = None
    patient_id: UUID
    amount_minor: int = Field(ge=1)
    currency: str = Field(default="PKR", min_length=1, max_length=8)


class ConsumeAdvanceRequest(BaseModel):
    amount_minor: int = Field(ge=1)
    expected_version: int = Field(ge=1)


@router.post("/payments", status_code=201)
def create_payment(
    body: CreatePaymentRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    branch_id = body.branch_id or user.branch_id
    return _svc(db).create_payment(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        invoice_id=body.invoice_id,
        patient_id=body.patient_id,
        amount_minor=body.amount_minor,
        payment_method=body.payment_method,
        payment_type=body.payment_type,
        status=body.status,
        reference_no=body.reference_no,
        currency=body.currency,
        idempotency_key=body.idempotency_key,
        actor=user.user_id,
    )


@router.get("/payments")
def list_payments(
    branch_id: UUID | None = None,
    invoice_id: UUID | None = None,
    offset: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    bid = branch_id or user.branch_id
    items, total = _svc(db).list_payments(
        hospital_id=user.hospital_id,
        branch_id=bid,
        invoice_id=invoice_id,
        offset=offset,
        limit=limit,
    )
    return {"items": items, "total": total}


@router.get("/payments/{payment_id}")
def get_payment(
    payment_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    item = _svc(db).get_payment(payment_id, hospital_id=user.hospital_id)
    if item is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="payment not found")
    return item


@router.post("/advances", status_code=201)
def create_advance(
    body: CreateAdvanceRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    branch_id = body.branch_id or user.branch_id
    return _svc(db).create_advance(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        patient_id=body.patient_id,
        amount_minor=body.amount_minor,
        currency=body.currency,
        actor=user.user_id,
    )


@router.get("/advances")
def list_advances(
    branch_id: UUID | None = None,
    patient_id: UUID | None = None,
    offset: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    bid = branch_id or user.branch_id
    items, total = _svc(db).list_advances(
        hospital_id=user.hospital_id,
        branch_id=bid,
        patient_id=patient_id,
        offset=offset,
        limit=limit,
    )
    return {"items": items, "total": total}


@router.get("/advances/{advance_id}")
def get_advance(
    advance_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    item = _svc(db).get_advance(advance_id, hospital_id=user.hospital_id)
    if item is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="advance not found")
    return item


@router.post("/advances/{advance_id}/consume")
def consume_advance(
    advance_id: UUID,
    body: ConsumeAdvanceRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).consume_advance(
        advance_id,
        hospital_id=user.hospital_id,
        amount_minor=body.amount_minor,
        expected_version=body.expected_version,
        actor=user.user_id,
    )


class CreateApprovalRequest(BaseModel):
    branch_id: UUID | None = None
    request_type: str = Field(min_length=1, max_length=64)
    entity_type: str = Field(min_length=1, max_length=64)
    entity_id: UUID | None = None
    requested_amount_minor: int | None = Field(default=None, ge=0)
    reason: str | None = None


class ApproveRequest(BaseModel):
    expected_version: int = Field(ge=1)
    decision_note: str | None = None


class RejectRequest(BaseModel):
    expected_version: int = Field(ge=1)
    decision_note: str | None = None


class CancelRequest(BaseModel):
    expected_version: int = Field(ge=1)


@router.post("/approvals", status_code=201)
def create_approval_request(
    body: CreateApprovalRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    branch_id = body.branch_id or user.branch_id
    return _svc(db).create_approval_request(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        request_type=body.request_type,
        entity_type=body.entity_type,
        entity_id=body.entity_id,
        requested_amount_minor=body.requested_amount_minor,
        reason=body.reason,
        actor=user.user_id,
    )


@router.get("/approvals")
def list_approval_requests(
    branch_id: UUID | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    bid = branch_id or user.branch_id
    items, total = _svc(db).list_approval_requests(
        hospital_id=user.hospital_id,
        branch_id=bid,
        status=status,
        offset=offset,
        limit=limit,
    )
    return {"items": items, "total": total}


@router.get("/approvals/{approval_request_id}")
def get_approval_request(
    approval_request_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    item = _svc(db).get_approval_request(approval_request_id, hospital_id=user.hospital_id)
    if item is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="approval request not found")
    return item


@router.post("/approvals/{approval_request_id}/approve")
def approve_approval_request(
    approval_request_id: UUID,
    body: ApproveRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).approve_approval_request(
        approval_request_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
        decision_note=body.decision_note,
    )


@router.post("/approvals/{approval_request_id}/reject")
def reject_approval_request(
    approval_request_id: UUID,
    body: RejectRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).reject_approval_request(
        approval_request_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
        decision_note=body.decision_note,
    )


@router.post("/approvals/{approval_request_id}/cancel")
def cancel_approval_request(
    approval_request_id: UUID,
    body: CancelRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).cancel_approval_request(
        approval_request_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
    )


@router.get("/approvals/matrix")
def list_approval_matrix(
    request_type: str | None = None,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> list[dict[str, Any]]:
    return _svc(db).list_approval_matrix(
        hospital_id=user.hospital_id,
        request_type=request_type,
    )


class OpenShiftRequest(BaseModel):
    branch_id: UUID | None = None
    cashier_id: UUID | None = None
    opening_float_minor: int = Field(default=0, ge=0)
    currency: str = Field(default="PKR", min_length=1, max_length=8)


class CloseShiftRequest(BaseModel):
    closing_float_minor: int | None = None
    expected_version: int = Field(ge=1)


@router.post("/cashier-shifts", status_code=201)
def open_shift(
    body: OpenShiftRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    branch_id = body.branch_id or user.branch_id
    cashier_id = body.cashier_id or user.user_id
    return _svc(db).open_shift(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        cashier_id=cashier_id,
        opening_float_minor=body.opening_float_minor,
        currency=body.currency,
        actor=user.user_id,
    )


@router.get("/cashier-shifts")
def list_shifts(
    branch_id: UUID | None = None,
    cashier_id: UUID | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    bid = branch_id or user.branch_id
    items, total = _svc(db).list_shifts(
        hospital_id=user.hospital_id,
        branch_id=bid,
        cashier_id=cashier_id,
        status=status,
        offset=offset,
        limit=limit,
    )
    return {"items": items, "total": total}


@router.get("/cashier-shifts/{shift_id}")
def get_shift(
    shift_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:read")),
) -> dict[str, Any]:
    item = _svc(db).get_shift(shift_id, hospital_id=user.hospital_id)
    if item is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="cashier shift not found")
    return item


@router.post("/cashier-shifts/{shift_id}/close")
def close_shift(
    shift_id: UUID,
    body: CloseShiftRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).close_shift(
        shift_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        closing_float_minor=body.closing_float_minor,
        actor=user.user_id,
    )


@router.post("/cashier-shifts/{shift_id}/reconcile")
def reconcile_shift(
    shift_id: UUID,
    body: CloseShiftRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("billing:manage")),
) -> dict[str, Any]:
    return _svc(db).reconcile_shift(
        shift_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
    )
