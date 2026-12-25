"""HTTP API for Phase 4 Pharmacy (PHAR-001..012, ADR-006/007)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.shared.audit import AuditWriter

from .application import (
    DispenseItemInput,
    PharmacyService,
    PurchaseItemInput,
    SaleItemInput,
)
from .infrastructure import PgPharmacyRepository

router = APIRouter(prefix="/api/v1/pharmacy", tags=["pharmacy"])


def _svc(db: Session, audit: AuditWriter) -> PharmacyService:
    return PharmacyService(PgPharmacyRepository(db), audit)


# ---------- catalogue extension ----------


class UpdateMedicineRequest(BaseModel):
    version: int = Field(ge=1)
    storage_class: str | None = None
    prescription_only: bool | None = None
    controlled: bool | None = None


class AddUnitRequest(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)


@router.get("/medicines")
def list_medicines(
    user: CurrentUser = Depends(require_permissions("medicine:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).list_medicines(hospital_id=user.hospital_id)


@router.patch("/medicines/{medicine_id}")
def update_medicine(
    medicine_id: UUID,
    body: UpdateMedicineRequest,
    user: CurrentUser = Depends(require_permissions("medicine:manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    svc = _svc(db, audit)
    result = svc.update_medicine(
        medicine_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
        expected_version=body.version,
        storage_class=body.storage_class,
        prescription_only=body.prescription_only,
        controlled=body.controlled,
    )
    db.commit()
    return result


@router.get("/medicine-units")
def list_units(
    user: CurrentUser = Depends(require_permissions("medicine:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).list_units(hospital_id=user.hospital_id)


@router.post("/medicine-units", status_code=201)
def add_unit(
    body: AddUnitRequest,
    user: CurrentUser = Depends(require_permissions("medicine:manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    svc = _svc(db, audit)
    result = svc.add_unit(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        code=body.code,
        name=body.name,
        actor_id=user.user_id,
    )
    db.commit()
    return result


# ---------- stock & batches ----------


class QuarantineRequest(BaseModel):
    batch_id: UUID
    reason: str = Field(min_length=1, max_length=500)


class CorrectionRequest(BaseModel):
    stock_transaction_id: UUID
    quantity: Decimal = Field(gt=0)
    reason: str = Field(min_length=1, max_length=1000)
    approver_id: UUID


@router.get("/stock")
def stock_summary(
    user: CurrentUser = Depends(require_permissions("pharmacy:stock_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return [
        dict(r)
        for r in PgPharmacyRepository(db).all_batch_balances(
            hospital_id=user.hospital_id, branch_id=user.branch_id
        )
    ]


@router.get("/batches")
def list_batches(
    medicine_id: UUID | None = Query(default=None),
    user: CurrentUser = Depends(require_permissions("pharmacy:stock_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    repo = PgPharmacyRepository(db)
    if medicine_id is None:
        rows = repo.all_batch_balances(hospital_id=user.hospital_id, branch_id=user.branch_id)
        return [dict(r) for r in rows]
    return [
        {
            "batch_id": str(b.batch_id),
            "batch_no": b.batch_no,
            "expiry_date": b.expiry_date,
            "on_hand": b.on_hand,
            "status": b.status,
        }
        for b in repo.lock_batches(
            medicine_id=medicine_id, hospital_id=user.hospital_id, branch_id=user.branch_id
        )
    ]


@router.post("/batches/quarantine")
def quarantine_batch(
    body: QuarantineRequest,
    user: CurrentUser = Depends(require_permissions("pharmacy:stock_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    svc = _svc(db, audit)
    result = svc.quarantine_batch(
        body.batch_id,
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
        reason=body.reason,
    )
    db.commit()
    return result


@router.get("/stock/transactions")
def list_stock_transactions(
    limit: int = Query(default=100, ge=1, le=500),
    user: CurrentUser = Depends(require_permissions("pharmacy:stock_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).list_stock_transactions(
        hospital_id=user.hospital_id, branch_id=user.branch_id, limit=limit
    )


@router.post("/stock/corrections")
def correct_stock(
    body: CorrectionRequest,
    user: CurrentUser = Depends(require_permissions("pharmacy:stock_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    svc = _svc(db, audit)
    result = svc.correct_stock(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
        stock_transaction_id=body.stock_transaction_id,
        quantity=body.quantity,
        reason=body.reason,
        approver_id=body.approver_id,
    )
    db.commit()
    return result


# ---------- purchases ----------


class PurchaseItemRequest(BaseModel):
    medicine_id: UUID
    batch_no: str = Field(min_length=1, max_length=100)
    expiry_date: date
    quantity: Decimal = Field(gt=0)
    unit_cost: Decimal = Field(ge=0)


class PurchaseRequest(BaseModel):
    purchase_no: str = Field(min_length=1, max_length=60)
    supplier_name: str = Field(min_length=1, max_length=180)
    items: list[PurchaseItemRequest] = Field(min_length=1)
    second_signer_id: UUID | None = None


@router.post("/purchases", status_code=201)
def create_purchase(
    body: PurchaseRequest,
    user: CurrentUser = Depends(require_permissions("pharmacy:purchase_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    svc = _svc(db, audit)
    result = svc.receive_purchase(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
        purchase_no=body.purchase_no,
        supplier_name=body.supplier_name,
        items=[
            PurchaseItemInput(
                medicine_id=i.medicine_id,
                batch_no=i.batch_no,
                expiry_date=i.expiry_date,
                quantity=i.quantity,
                unit_cost=i.unit_cost,
            )
            for i in body.items
        ],
        second_signer_id=body.second_signer_id,
    )
    db.commit()
    return result


@router.get("/purchases")
def list_purchases(
    user: CurrentUser = Depends(require_permissions("pharmacy:purchase_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).list_purchases(
        hospital_id=user.hospital_id, branch_id=user.branch_id
    )


# ---------- dispensing ----------


class DispenseItemRequest(BaseModel):
    prescription_item_id: UUID
    quantity: Decimal = Field(gt=0)
    batch_id: UUID | None = None


class DispenseRequest(BaseModel):
    prescription_id: UUID
    items: list[DispenseItemRequest] = Field(min_length=1)
    verified_by: UUID | None = None
    allergy_override_reason: str | None = None
    fefo_override_reason: str | None = None
    controlled_second_signer_id: UUID | None = None


@router.get("/dispensings/queue")
def dispensing_queue(
    user: CurrentUser = Depends(require_permissions("pharmacy:dispense_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).list_dispensing_queue(
        hospital_id=user.hospital_id, branch_id=user.branch_id
    )


@router.post("/dispensings")
def dispense(
    body: DispenseRequest,
    user: CurrentUser = Depends(
        require_permissions("pharmacy:dispense_manage", "pharmacy:dispense_verify")
    ),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    svc = _svc(db, audit)
    result = svc.dispense(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
        prescription_id=body.prescription_id,
        items=[
            DispenseItemInput(
                prescription_item_id=i.prescription_item_id,
                quantity=i.quantity,
                batch_id=i.batch_id,
            )
            for i in body.items
        ],
        verified_by=body.verified_by,
        allergy_override_reason=body.allergy_override_reason,
        fefo_override_reason=body.fefo_override_reason,
        controlled_second_signer_id=body.controlled_second_signer_id,
    )
    db.commit()
    return result


@router.get("/dispensings/{dispensing_id}")
def get_dispensing(
    dispensing_id: UUID,
    user: CurrentUser = Depends(require_permissions("pharmacy:dispense_read")),
    db: Session = Depends(get_db),
) -> dict[str, Any] | None:
    return PgPharmacyRepository(db).get_dispensing(
        dispensing_id, hospital_id=user.hospital_id, branch_id=user.branch_id
    )


# ---------- POS ----------


class SaleItemRequest(BaseModel):
    medicine_id: UUID
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)


class SaleRequest(BaseModel):
    items: list[SaleItemRequest] = Field(min_length=1)
    idempotency_key: str = Field(min_length=1, max_length=120)
    patient_id: UUID | None = None
    prescription_id: UUID | None = None
    payment_method: str = "CASH"


@router.post("/sales", status_code=201)
def create_sale(
    body: SaleRequest,
    user: CurrentUser = Depends(require_permissions("pharmacy:sale_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    svc = _svc(db, audit)
    result = svc.create_sale(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
        items=[
            SaleItemInput(
                medicine_id=i.medicine_id,
                quantity=i.quantity,
                unit_price=i.unit_price,
            )
            for i in body.items
        ],
        idempotency_key=body.idempotency_key,
        patient_id=body.patient_id,
        prescription_id=body.prescription_id,
        payment_method=body.payment_method,
    )
    db.commit()
    return result


@router.get("/sales")
def list_sales(
    user: CurrentUser = Depends(require_permissions("pharmacy:sale_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).list_sales(
        hospital_id=user.hospital_id, branch_id=user.branch_id
    )


@router.get("/sales/{sale_id}/receipt")
def sale_receipt(
    sale_id: UUID,
    user: CurrentUser = Depends(require_permissions("pharmacy:sale_read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    repo = PgPharmacyRepository(db)
    sale = repo.get_sale(sale_id, hospital_id=user.hospital_id, branch_id=user.branch_id)
    if sale is None:
        raise ValueError("sale not found")
    return {"sale": sale, "items": repo.get_sale_items(sale_id), "interim_payment": True}


@router.get("/sales/{sale_id}/labels")
def sale_labels(
    sale_id: UUID,
    user: CurrentUser = Depends(require_permissions("pharmacy:sale_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).get_sale_items(sale_id)


# ---------- returns ----------


class ReturnRequest(BaseModel):
    sale_id: UUID
    sale_item_id: UUID
    quantity: Decimal = Field(gt=0)
    reason: str = Field(min_length=1, max_length=500)


class ResolveReturnRequest(BaseModel):
    resolution: str = Field(pattern="^(RESTOCKED|WRITTEN_OFF)$")
    reason: str = Field(min_length=1, max_length=1000)


@router.post("/returns", status_code=201)
def record_return(
    body: ReturnRequest,
    user: CurrentUser = Depends(require_permissions("pharmacy:return_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    svc = _svc(db, audit)
    result = svc.record_return(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
        sale_id=body.sale_id,
        sale_item_id=body.sale_item_id,
        quantity=body.quantity,
        reason=body.reason,
    )
    db.commit()
    return result


@router.get("/returns")
def list_returns(
    user: CurrentUser = Depends(require_permissions("pharmacy:return_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).list_returns(
        hospital_id=user.hospital_id, branch_id=user.branch_id
    )


@router.post("/returns/{return_id}/resolve")
def resolve_return(
    return_id: UUID,
    body: ResolveReturnRequest,
    user: CurrentUser = Depends(require_permissions("pharmacy:return_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    svc = _svc(db, audit)
    result = svc.resolve_return(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
        return_id=return_id,
        resolution=body.resolution,
        reason=body.reason,
    )
    db.commit()
    return result


# ---------- controlled drugs ----------


class ControlledEntryRequest(BaseModel):
    medicine_id: UUID
    movement_type: str = Field(pattern="^(RECEIPT|ISSUE|ADJUSTMENT)$")
    quantity_in: Decimal = Field(ge=0)
    quantity_out: Decimal = Field(ge=0)
    source_type: str = Field(min_length=1, max_length=50)
    source_id: UUID
    patient_id: UUID | None = None
    prescription_id: UUID | None = None
    signer_one_id: UUID
    signer_two_id: UUID
    discrepancy_note: str | None = None


@router.get("/controlled-drug-register")
def controlled_register(
    medicine_id: UUID | None = Query(default=None),
    user: CurrentUser = Depends(require_permissions("pharmacy:controlled_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).list_controlled_entries(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        medicine_id=medicine_id,
    )


@router.post("/controlled-drug-register/entries", status_code=201)
def controlled_entry(
    body: ControlledEntryRequest,
    user: CurrentUser = Depends(require_permissions("pharmacy:controlled_manage")),
    db: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> dict[str, Any]:
    if body.quantity_in == 0 and body.quantity_out == 0:
        raise ValueError("controlled movement requires a non-zero quantity")
    if body.quantity_in > 0 and body.quantity_out > 0:
        raise ValueError("controlled movement must have a single direction")
    svc = _svc(db, audit)
    result = svc.record_controlled_entry(
        hospital_id=user.hospital_id,
        branch_id=user.branch_id,
        actor_id=user.user_id,
        medicine_id=body.medicine_id,
        movement_type=body.movement_type,
        quantity_in=body.quantity_in,
        quantity_out=body.quantity_out,
        source_type=body.source_type,
        source_id=body.source_id,
        patient_id=body.patient_id,
        prescription_id=body.prescription_id,
        signer_one_id=body.signer_one_id,
        signer_two_id=body.signer_two_id,
        discrepancy_note=body.discrepancy_note,
    )
    db.commit()
    return result


# ---------- alerts ----------


@router.get("/alerts")
def alerts(
    user: CurrentUser = Depends(require_permissions("pharmacy:alert_read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return PgPharmacyRepository(db).list_alerts(
        hospital_id=user.hospital_id, branch_id=user.branch_id
    )
