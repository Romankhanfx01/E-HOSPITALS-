"""HTTP API for Phase 6.6 inventory / procurement (INV-001)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_db
from ehospital.modules.organization.api.dependencies import require_permissions

from .application import InventoryService
from .infrastructure import PostgresInventoryRepository

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])


def _svc(db: Session) -> InventoryService:
    return InventoryService(PostgresInventoryRepository(db))


# -- suppliers --------------------------------------------------------------

class CreateSupplierRequest(BaseModel):
    branch_id: UUID | None = None
    supplier_code: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=255)
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    status: str = Field(default="ACTIVE", pattern="^(ACTIVE|INACTIVE)$")


class UpdateSupplierRequest(BaseModel):
    expected_version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    status: str | None = Field(default=None, pattern="^(ACTIVE|INACTIVE)$")


@router.post("/suppliers", status_code=201)
def create_supplier(
    body: CreateSupplierRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:manage")),
) -> dict[str, Any]:
    branch_id = body.branch_id or user.branch_id
    return _svc(db).create_supplier(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        supplier_code=body.supplier_code,
        name=body.name,
        contact_person=body.contact_person,
        phone=body.phone,
        email=body.email,
        address=body.address,
        status=body.status,
        actor=user.user_id,
    )


@router.get("/suppliers")
def list_suppliers(
    branch_id: UUID | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:read")),
) -> dict[str, Any]:
    bid = branch_id or user.branch_id
    items, total = _svc(db).list_suppliers(
        hospital_id=user.hospital_id,
        branch_id=bid,
        status=status,
        offset=offset,
        limit=limit,
    )
    return {"items": items, "total": total}


@router.get("/suppliers/{supplier_id}")
def get_supplier(
    supplier_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:read")),
) -> dict[str, Any]:
    item = _svc(db).get_supplier(supplier_id, hospital_id=user.hospital_id)
    if item is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="supplier not found")
    return item


@router.put("/suppliers/{supplier_id}")
def update_supplier(
    supplier_id: UUID,
    body: UpdateSupplierRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:manage")),
) -> dict[str, Any]:
    return _svc(db).update_supplier(
        supplier_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        name=body.name,
        contact_person=body.contact_person,
        phone=body.phone,
        email=body.email,
        address=body.address,
        status=body.status,
        actor=user.user_id,
    )


@router.delete("/suppliers/{supplier_id}")
def delete_supplier(
    supplier_id: UUID,
    body: UpdateSupplierRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:manage")),
) -> dict[str, Any]:
    return _svc(db).delete_supplier(
        supplier_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
    )


# -- goods receipts ---------------------------------------------------------

class CreateGoodsReceiptRequest(BaseModel):
    branch_id: UUID | None = None
    receipt_no: str = Field(min_length=1, max_length=60)
    supplier_id: UUID | None = None
    supplier_name: str = Field(min_length=1, max_length=255)
    purchase_order_no: str | None = Field(default=None, max_length=60)
    currency: str = Field(default="PKR", min_length=1, max_length=8)


class AddGoodsReceiptItemRequest(BaseModel):
    medicine_id: UUID
    batch_id: UUID | None = None
    batch_no: str = Field(min_length=1, max_length=100)
    expiry_date: date
    quantity: Decimal = Field(gt=0)
    unit_cost_minor: int = Field(ge=0)


class PostVoidRequest(BaseModel):
    expected_version: int = Field(ge=1)


@router.post("/goods-receipts", status_code=201)
def create_goods_receipt(
    body: CreateGoodsReceiptRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:manage")),
) -> dict[str, Any]:
    branch_id = body.branch_id or user.branch_id
    return _svc(db).create_goods_receipt(
        hospital_id=user.hospital_id,
        branch_id=branch_id,
        receipt_no=body.receipt_no,
        supplier_id=body.supplier_id,
        supplier_name=body.supplier_name,
        purchase_order_no=body.purchase_order_no,
        currency=body.currency,
        actor=user.user_id,
    )


@router.post("/goods-receipts/{receipt_id}/items")
def add_goods_receipt_item(
    receipt_id: UUID,
    body: AddGoodsReceiptItemRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:manage")),
) -> dict[str, Any]:
    return _svc(db).add_goods_receipt_item(
        receipt_id=receipt_id,
        hospital_id=user.hospital_id,
        medicine_id=body.medicine_id,
        batch_id=body.batch_id,
        batch_no=body.batch_no,
        expiry_date=body.expiry_date,
        quantity=body.quantity,
        unit_cost_minor=body.unit_cost_minor,
        actor=user.user_id,
    )


@router.get("/goods-receipts")
def list_goods_receipts(
    branch_id: UUID | None = None,
    supplier_id: UUID | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:read")),
) -> dict[str, Any]:
    bid = branch_id or user.branch_id
    items, total = _svc(db).list_goods_receipts(
        hospital_id=user.hospital_id,
        branch_id=bid,
        supplier_id=supplier_id,
        status=status,
        offset=offset,
        limit=limit,
    )
    return {"items": items, "total": total}


@router.get("/goods-receipts/{receipt_id}")
def get_goods_receipt(
    receipt_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:read")),
) -> dict[str, Any]:
    item = _svc(db).get_goods_receipt(receipt_id, hospital_id=user.hospital_id)
    if item is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="goods receipt not found")
    return item


@router.get("/goods-receipts/{receipt_id}/items")
def list_goods_receipt_items(
    receipt_id: UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:read")),
) -> list[dict[str, Any]]:
    return _svc(db).list_goods_receipt_items(receipt_id)


@router.post("/goods-receipts/{receipt_id}/post")
def post_goods_receipt(
    receipt_id: UUID,
    body: PostVoidRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:manage")),
) -> dict[str, Any]:
    return _svc(db).post_goods_receipt(
        receipt_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
    )


@router.post("/goods-receipts/{receipt_id}/void")
def void_goods_receipt(
    receipt_id: UUID,
    body: PostVoidRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permissions("inventory:manage")),
) -> dict[str, Any]:
    return _svc(db).void_goods_receipt(
        receipt_id,
        hospital_id=user.hospital_id,
        expected_version=body.expected_version,
        actor=user.user_id,
    )
