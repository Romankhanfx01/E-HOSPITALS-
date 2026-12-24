"""HTTP API for laboratory orders (Phase 3.2, LAB-001)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.shared.audit import AuditWriter

from .orders_application import CreateLabOrder, LabOrderService
from .orders_domain import LabOrder
from .orders_infrastructure import PgLabOrderRepository

router = APIRouter(prefix="/api/v1/lab", tags=["laboratory orders"])


def _svc(db: Session) -> LabOrderService:
    return LabOrderService(PgLabOrderRepository(db))


def _resolve_doctor_id(db: Session, user_id: UUID) -> UUID | None:
    """Map an authenticated user to a doctor_id when one exists.

    lab_orders.ordered_by has a foreign key to doctors(doctor_id), not users(user_id).
    Lab staff without a doctor record leave ordered_by NULL.
    """
    row = db.execute(
        text(
            "SELECT d.doctor_id FROM ehospital.doctors d "
            "JOIN ehospital.staff s ON s.staff_id = d.staff_id "
            "WHERE s.user_id = :uid LIMIT 1"
        ),
        {"uid": str(user_id)},
    ).fetchone()
    return UUID(str(row[0])) if row is not None else None


class LabOrderItemOut(BaseModel):
    lab_order_item_id: UUID
    lab_test_id: UUID
    status: str


class LabOrderOut(BaseModel):
    lab_order_id: UUID
    hospital_id: UUID
    branch_id: UUID
    visit_id: UUID
    ordered_by: UUID | None
    priority: str
    status: str
    version: int
    items: list[LabOrderItemOut]


def _to_out(o: LabOrder) -> LabOrderOut:
    return LabOrderOut(
        lab_order_id=o.lab_order_id,
        hospital_id=o.hospital_id,
        branch_id=o.branch_id,
        visit_id=o.visit_id,
        ordered_by=o.ordered_by,
        priority=o.priority,
        status=o.status,
        version=o.version,
        items=[
            LabOrderItemOut(
                lab_order_item_id=i.lab_order_item_id, lab_test_id=i.lab_test_id, status=i.status
            )
            for i in o.items
        ],
    )


class CreateLabOrderRequest(BaseModel):
    visit_id: UUID
    priority: str = "ROUTINE"
    test_ids: list[UUID] = Field(min_length=1)


@router.post("/orders", response_model=LabOrderOut, status_code=201)
def create_order(
    body: CreateLabOrderRequest,
    user: CurrentUser = Depends(require_permissions("lab:order_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> LabOrderOut:
    svc = _svc(db)
    order = svc.create(
        CreateLabOrder(
            hospital_id=user.hospital_id,
            branch_id=user.branch_id,
            visit_id=body.visit_id,
            ordered_by=_resolve_doctor_id(db, user.user_id),
            priority=body.priority,
            test_ids=body.test_ids,
        ),
        actor_id=user.user_id,
    )
    db.commit()
    return _to_out(order)


@router.get("/orders", response_model=list[LabOrderOut])
def list_orders(
    visit_id: UUID = Query(...),
    user: CurrentUser = Depends(require_permissions("lab:order_read")),
    db: Session = Depends(get_db),
) -> list[LabOrderOut]:
    svc = _svc(db)
    orders = svc.list_for_visit(visit_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
    return [_to_out(o) for o in orders]


@router.get("/orders/{order_id}", response_model=LabOrderOut)
def get_order(
    order_id: UUID,
    user: CurrentUser = Depends(require_permissions("lab:order_read")),
    db: Session = Depends(get_db),
) -> LabOrderOut:
    svc = _svc(db)
    order = svc.get(order_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
    return _to_out(order)


class CancelOrderRequest(BaseModel):
    version: int = Field(ge=1)


@router.post("/orders/{order_id}/cancel", response_model=LabOrderOut)
def cancel_order(
    order_id: UUID,
    body: CancelOrderRequest,
    user: CurrentUser = Depends(require_permissions("lab:order_manage")),
    db: Session = Depends(get_db),
) -> LabOrderOut:
    svc = _svc(db)
    order = svc.cancel(
        order_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        version=body.version,
        actor_id=user.user_id,
    )
    db.commit()
    return _to_out(order)
