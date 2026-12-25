"""Inventory application service (Phase 6.6)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from ehospital.shared.errors import AppError

from .domain import validate_amount, validate_quantity, validate_status


class InventoryService:
    def __init__(self, repo: Any, *, permission_checker: Any = None) -> None:
        self._repo = repo

    # -- suppliers -----------------------------------------------------------

    def create_supplier(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        supplier_code: str,
        name: str,
        contact_person: str | None = None,
        phone: str | None = None,
        email: str | None = None,
        address: str | None = None,
        status: str = "ACTIVE",
        actor: UUID,
    ) -> dict[str, Any]:
        validate_status(status)
        if not supplier_code.strip() or not name.strip():
            raise AppError("INV_INVALID_INPUT", "supplier_code and name required", 422)
        return cast(
            dict[str, Any],
            self._repo.create_supplier(
                hospital_id=hospital_id,
                branch_id=branch_id,
                supplier_code=supplier_code.strip(),
                name=name.strip(),
                contact_person=contact_person,
                phone=phone,
                email=email,
                address=address,
                status=status,
                created_by=actor,
            ),
        )

    def list_suppliers(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = self._repo.list_suppliers(
            hospital_id=hospital_id,
            branch_id=branch_id,
            status=status,
            offset=offset,
            limit=limit,
        )
        return cast(list[dict[str, Any]], rows), int(total)

    def get_supplier(self, supplier_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        r = self._repo.get_supplier(supplier_id, hospital_id=hospital_id)
        return cast(dict[str, Any], r) if r is not None else None

    def update_supplier(
        self,
        supplier_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        name: str | None = None,
        contact_person: str | None = None,
        phone: str | None = None,
        email: str | None = None,
        address: str | None = None,
        status: str | None = None,
        actor: UUID,
    ) -> dict[str, Any]:
        if status is not None:
            validate_status(status)
        try:
            return cast(
                dict[str, Any],
                self._repo.update_supplier(
                    supplier_id,
                    hospital_id=hospital_id,
                    expected_version=expected_version,
                    name=name.strip() if name else None,
                    contact_person=contact_person,
                    phone=phone,
                    email=email,
                    address=address,
                    status=status,
                    updated_by=actor,
                ),
            )
        except ValueError as exc:
            raise AppError("INV_VERSION_CONFLICT", str(exc), 409) from exc

    def delete_supplier(
        self,
        supplier_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            return cast(
                dict[str, Any],
                self._repo.delete_supplier(
                    supplier_id,
                    hospital_id=hospital_id,
                    expected_version=expected_version,
                    deleted_by=actor,
                ),
            )
        except ValueError as exc:
            raise AppError("INV_VERSION_CONFLICT", str(exc), 409) from exc

    # -- goods receipts ------------------------------------------------------

    def create_goods_receipt(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        receipt_no: str,
        supplier_id: UUID | None,
        supplier_name: str,
        purchase_order_no: str | None = None,
        currency: str = "PKR",
        actor: UUID,
    ) -> dict[str, Any]:
        if not receipt_no.strip() or not supplier_name.strip():
            raise AppError("INV_INVALID_INPUT", "receipt_no and supplier_name required", 422)
        validate_amount(0)
        return cast(
            dict[str, Any],
            self._repo.create_goods_receipt(
                hospital_id=hospital_id,
                branch_id=branch_id,
                receipt_no=receipt_no.strip(),
                supplier_id=supplier_id,
                supplier_name=supplier_name.strip(),
                purchase_order_no=purchase_order_no,
                currency=currency or "PKR",
                received_by=actor,
            ),
        )

    def add_goods_receipt_item(
        self,
        *,
        receipt_id: UUID,
        hospital_id: UUID,
        medicine_id: UUID,
        batch_id: UUID | None,
        batch_no: str,
        expiry_date: date,
        quantity: Decimal,
        unit_cost_minor: int,
        actor: UUID,
    ) -> dict[str, Any]:
        validate_quantity(quantity)
        validate_amount(unit_cost_minor)
        validate_amount(0)
        line_amount_minor = int(quantity) * int(unit_cost_minor)
        return cast(
            dict[str, Any],
            self._repo.add_goods_receipt_item(
                receipt_id=receipt_id,
                medicine_id=medicine_id,
                batch_id=batch_id,
                batch_no=batch_no.strip(),
                expiry_date=expiry_date,
                quantity=quantity,
                unit_cost_minor=unit_cost_minor,
                line_amount_minor=line_amount_minor,
            ),
        )

    def list_goods_receipts(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        supplier_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = self._repo.list_goods_receipts(
            hospital_id=hospital_id,
            branch_id=branch_id,
            supplier_id=supplier_id,
            status=status,
            offset=offset,
            limit=limit,
        )
        return cast(list[dict[str, Any]], rows), int(total)

    def get_goods_receipt(self, receipt_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        r = self._repo.get_goods_receipt(receipt_id, hospital_id=hospital_id)
        return cast(dict[str, Any], r) if r is not None else None

    def list_goods_receipt_items(self, receipt_id: UUID) -> list[dict[str, Any]]:
        return cast(list[dict[str, Any]], self._repo.list_goods_receipt_items(receipt_id))

    def post_goods_receipt(
        self,
        receipt_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            return cast(
                dict[str, Any],
                self._repo.post_goods_receipt(
                    receipt_id,
                    hospital_id=hospital_id,
                    expected_version=expected_version,
                    posted_by=actor,
                ),
            )
        except ValueError as exc:
            raise AppError("INV_VERSION_CONFLICT", str(exc), 409) from exc

    def void_goods_receipt(
        self,
        receipt_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            return cast(
                dict[str, Any],
                self._repo.void_goods_receipt(
                    receipt_id,
                    hospital_id=hospital_id,
                    expected_version=expected_version,
                    voided_by=actor,
                ),
            )
        except ValueError as exc:
            raise AppError("INV_VERSION_CONFLICT", str(exc), 409) from exc
