"""Inventory repository protocol (Phase 6.6)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID


class SupplierRepository(Protocol):
    def create_supplier(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        supplier_code: str,
        name: str,
        contact_person: str | None,
        phone: str | None,
        email: str | None,
        address: str | None,
        status: str,
        created_by: UUID,
    ) -> dict[str, Any]: ...

    def list_suppliers(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]: ...

    def get_supplier(self, supplier_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None: ...

    def update_supplier(
        self,
        supplier_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        name: str | None,
        contact_person: str | None,
        phone: str | None,
        email: str | None,
        address: str | None,
        status: str | None,
        updated_by: UUID,
    ) -> dict[str, Any]: ...

    def delete_supplier(
        self,
        supplier_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        deleted_by: UUID,
    ) -> dict[str, Any]: ...


class GoodsReceiptRepository(Protocol):
    def create_goods_receipt(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        receipt_no: str,
        supplier_id: UUID | None,
        supplier_name: str,
        purchase_order_no: str | None,
        currency: str,
        received_by: UUID,
    ) -> dict[str, Any]: ...

    def add_goods_receipt_item(
        self,
        *,
        receipt_id: UUID,
        medicine_id: UUID,
        batch_id: UUID | None,
        batch_no: str,
        expiry_date: date,
        quantity: Decimal,
        unit_cost_minor: int,
        line_amount_minor: int,
    ) -> dict[str, Any]: ...

    def list_goods_receipts(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        supplier_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]: ...

    def get_goods_receipt(
        self, receipt_id: UUID, *, hospital_id: UUID
    ) -> dict[str, Any] | None: ...

    def list_goods_receipt_items(self, receipt_id: UUID) -> list[dict[str, Any]]: ...

    def post_goods_receipt(
        self,
        receipt_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        posted_by: UUID,
    ) -> dict[str, Any]: ...

    def void_goods_receipt(
        self,
        receipt_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        voided_by: UUID,
    ) -> dict[str, Any]: ...
