"""Billing repository protocol (Phase 6.1 charge capture)."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID


class BillingRepository(Protocol):
    def ingest_charge_event(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID | None,
        source_module: str,
        source_aggregate_id: UUID | None,
        event_type: str,
        amount_minor: int,
        currency: str,
        idempotency_key: str,
        created_by: UUID,
    ) -> dict[str, Any]: ...

    def list_charge_events(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]: ...

    def get_charge_event(self, charge_event_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None: ...

    def mark_billed(
        self,
        charge_event_id: UUID,
        *,
        hospital_id: UUID,
        invoice_id: UUID,
        expected_version: int,
        billed_by: UUID,
    ) -> dict[str, Any]: ...

    def void_charge_event(
        self,
        charge_event_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        deleted_by: UUID,
    ) -> dict[str, Any]: ...

class InvoiceRepository(Protocol):
    def create_invoice(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID | None,
        invoice_type: str,
        currency: str,
        created_by: UUID,
    ) -> dict[str, Any]: ...

    def add_invoice_item(
        self,
        *,
        invoice_id: UUID,
        charge_event_id: UUID | None,
        description: str,
        quantity: int,
        unit_price_minor: int,
        amount_minor: int,
        tax_minor: int,
    ) -> dict[str, Any]: ...

    def list_invoices(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]: ...

    def get_invoice(self, invoice_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None: ...

    def get_invoice_items(self, invoice_id: UUID) -> list[dict[str, Any]]: ...

    def issue_invoice(
        self,
        invoice_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        issued_by: UUID,
    ) -> dict[str, Any]: ...

    def void_invoice(
        self,
        invoice_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        voided_by: UUID,
    ) -> dict[str, Any]: ...


class PaymentRepository(Protocol):
    def create_payment(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        invoice_id: UUID | None,
        patient_id: UUID | None,
        amount_minor: int,
        payment_method: str,
        payment_type: str,
        status: str,
        reference_no: str | None,
        currency: str,
        idempotency_key: str | None,
        created_by: UUID,
    ) -> dict[str, Any]: ...

    def list_payments(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        invoice_id: UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]: ...

    def get_payment(self, payment_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None: ...


class AdvanceRepository(Protocol):
    def create_advance(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID,
        amount_minor: int,
        currency: str,
        created_by: UUID,
    ) -> dict[str, Any]: ...

    def list_advances(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        patient_id: UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]: ...

    def get_advance(self, advance_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None: ...

    def consume_advance(
        self,
        advance_id: UUID,
        *,
        hospital_id: UUID,
        amount_minor: int,
        expected_version: int,
        consumed_by: UUID,
    ) -> dict[str, Any]: ...


class ApprovalRepository(Protocol):
    def create_approval_request(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        request_type: str,
        entity_type: str,
        entity_id: UUID | None,
        requested_amount_minor: int | None,
        reason: str | None,
        requested_by: UUID,
    ) -> dict[str, Any]: ...

    def list_approval_requests(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]: ...

    def get_approval_request(self, approval_request_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None: ...

    def approve_approval_request(
        self,
        approval_request_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        decided_by: UUID,
        decision_note: str | None,
    ) -> dict[str, Any]: ...

    def reject_approval_request(
        self,
        approval_request_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        decided_by: UUID,
        decision_note: str | None,
    ) -> dict[str, Any]: ...

    def cancel_approval_request(
        self,
        approval_request_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        decided_by: UUID,
    ) -> dict[str, Any]: ...

    def list_approval_matrix(
        self,
        *,
        hospital_id: UUID,
        request_type: str | None = None,
    ) -> list[dict[str, Any]]: ...


class CashierShiftRepository(Protocol):
    def open_shift(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        cashier_id: UUID,
        opening_float_minor: int,
        currency: str,
        opened_by: UUID,
    ) -> dict[str, Any]: ...

    def list_shifts(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        cashier_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]: ...

    def get_shift(self, shift_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None: ...

    def close_shift(
        self,
        shift_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        closing_float_minor: int | None,
        closed_by: UUID,
    ) -> dict[str, Any]: ...

    def reconcile_shift(
        self,
        shift_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        reconciled_by: UUID,
    ) -> dict[str, Any]: ...
