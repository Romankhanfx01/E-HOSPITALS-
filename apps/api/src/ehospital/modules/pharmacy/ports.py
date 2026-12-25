"""Ports for the Pharmacy module (Phase 4)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from .domain import BatchAvailability, StockAdjustment


class PharmacyRepository(Protocol):
    """Persistence boundary owned by Pharmacy; every stock change is ledger-backed."""

    def get_medicine(self, medicine_id: UUID, *, hospital_id: UUID) -> dict[str, object] | None: ...

    def list_medicines(self, *, hospital_id: UUID) -> list[dict[str, object]]: ...

    def update_medicine(
        self, medicine_id: UUID, *, hospital_id: UUID, expected_version: int, **fields: object
    ) -> dict[str, object]: ...

    def list_units(self, *, hospital_id: UUID) -> list[dict[str, object]]: ...

    def add_unit(
        self, *, hospital_id: UUID, code: str, name: str, actor_id: UUID
    ) -> dict[str, object]: ...

    def lock_batches(
        self, *, medicine_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> list[BatchAvailability]: ...

    def get_batch(
        self, batch_id: UUID, *, hospital_id: UUID, branch_id: UUID, for_update: bool = False
    ) -> dict[str, object] | None: ...

    def insert_batch(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        medicine_id: UUID,
        batch_no: str,
        expiry_date: date,
        unit_cost: Decimal,
        status: str,
        actor_id: UUID,
        quarantine_reason: str | None = None,
    ) -> UUID: ...

    def adjust_batch_stock(
        self,
        batch_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        direction: str,
        quantity: Decimal,
        source_type: str,
        source_id: UUID,
        actor_id: UUID,
        idempotency_key: str,
        reason: str | None = None,
        approved_by: UUID | None = None,
        linked_transaction_id: UUID | None = None,
    ) -> StockAdjustment: ...

    def list_stock_transactions(
        self, *, hospital_id: UUID, branch_id: UUID, limit: int
    ) -> list[dict[str, object]]: ...

    def get_stock_transaction(
        self, stock_transaction_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None: ...

    def get_prescription(
        self, prescription_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None: ...

    def list_prescription_items(self, prescription_id: UUID) -> list[dict[str, object]]: ...

    def dispensed_quantity(self, prescription_item_id: UUID) -> Decimal: ...

    def patient_allergens(self, patient_id: UUID, *, hospital_id: UUID) -> list[str]: ...

    def patient_is_deceased(self, patient_id: UUID, *, hospital_id: UUID) -> bool: ...

    def insert_dispensing(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        prescription_id: UUID,
        patient_id: UUID,
        dispensed_by: UUID,
        verified_by: UUID,
        status: str,
        allergy_override_reason: str | None,
        fefo_override_reason: str | None,
    ) -> UUID: ...

    def insert_dispensing_item(
        self,
        *,
        dispensing_id: UUID,
        prescription_item_id: UUID,
        medicine_id: UUID,
        batch_id: UUID,
        quantity: Decimal,
        fefo_rank: int,
    ) -> None: ...

    def get_dispensing(
        self, dispensing_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None: ...

    def list_dispensing_queue(
        self, *, hospital_id: UUID, branch_id: UUID
    ) -> list[dict[str, object]]: ...

    def insert_purchase(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        purchase_no: str,
        supplier_name: str,
        actor_id: UUID,
    ) -> UUID: ...

    def insert_purchase_item(
        self,
        *,
        purchase_id: UUID,
        medicine_id: UUID,
        batch_id: UUID,
        batch_no: str,
        expiry_date: date,
        quantity: Decimal,
        unit_cost: Decimal,
    ) -> None: ...

    def list_purchases(self, *, hospital_id: UUID, branch_id: UUID) -> list[dict[str, object]]: ...

    def insert_alert(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        alert_type: str,
        medicine_id: UUID | None,
        batch_id: UUID | None,
        message: str,
    ) -> UUID: ...

    def list_alerts(self, *, hospital_id: UUID, branch_id: UUID) -> list[dict[str, object]]: ...

    def alert_config(self, *, hospital_id: UUID, branch_id: UUID) -> tuple[Decimal, int]: ...

    def get_sale_by_idempotency_key(self, idempotency_key: str) -> dict[str, object] | None: ...

    def insert_sale(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        sale_no: str,
        patient_id: UUID | None,
        prescription_id: UUID | None,
        interim_amount: Decimal,
        payment_method: str,
        idempotency_key: str,
        actor_id: UUID,
    ) -> UUID: ...

    def insert_sale_item(
        self,
        *,
        sale_id: UUID,
        medicine_id: UUID,
        batch_id: UUID,
        quantity: Decimal,
        unit_price: Decimal,
        fefo_rank: int,
    ) -> UUID: ...

    def get_sale(
        self, sale_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None: ...

    def list_sales(self, *, hospital_id: UUID, branch_id: UUID) -> list[dict[str, object]]: ...

    def get_sale_items(self, sale_id: UUID) -> list[dict[str, object]]: ...

    def insert_return(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        sale_id: UUID,
        sale_item_id: UUID,
        quantity: Decimal,
        quarantine_batch_id: UUID,
        reason: str,
        actor_id: UUID,
        stock_transaction_id: UUID,
    ) -> UUID: ...

    def get_return(
        self, return_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None: ...

    def list_returns(self, *, hospital_id: UUID, branch_id: UUID) -> list[dict[str, object]]: ...

    def resolve_return(
        self,
        return_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        resolution: str,
        resolved_by: UUID,
        reason: str,
        stock_transaction_id: UUID,
    ) -> None: ...

    def last_controlled_balance(
        self, *, hospital_id: UUID, branch_id: UUID, medicine_id: UUID
    ) -> Decimal: ...

    def insert_controlled_entry(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        medicine_id: UUID,
        batch_id: UUID | None,
        movement_type: str,
        quantity_in: Decimal,
        quantity_out: Decimal,
        running_balance: Decimal,
        source_type: str,
        source_id: UUID,
        patient_id: UUID | None,
        prescription_id: UUID | None,
        signer_one_id: UUID,
        signer_two_id: UUID,
        discrepancy: bool,
        discrepancy_note: str | None,
    ) -> UUID: ...

    def list_controlled_entries(
        self, *, hospital_id: UUID, branch_id: UUID, medicine_id: UUID | None
    ) -> list[dict[str, object]]: ...

    def user_has_permission(self, user_id: UUID, code: str) -> bool: ...

    def user_full_name(self, user_id: UUID) -> str | None: ...

    def all_batch_balances(
        self, *, hospital_id: UUID, branch_id: UUID
    ) -> Sequence[dict[str, object]]: ...
