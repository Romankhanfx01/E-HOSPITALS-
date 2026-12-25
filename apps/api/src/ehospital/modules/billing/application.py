"""Billing application service (Phase 6.1 charge capture)."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from ehospital.shared.errors import AppError


class BillingService:
    def __init__(self, repo: Any, *, permission_checker: Any = None) -> None:
        self._repo = repo

    def ingest(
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
        actor: UUID,
    ) -> dict[str, Any]:
        if not source_module.strip() or not event_type.strip() or not idempotency_key.strip():
            raise AppError("BILL_INVALID_INPUT", "source_module, event_type, idempotency_key required", 422)
        if amount_minor < 0:
            raise AppError("BILL_INVALID_AMOUNT", "amount_minor must be >= 0", 422)
        result = self._repo.ingest_charge_event(
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            source_module=source_module.strip(),
            source_aggregate_id=source_aggregate_id,
            event_type=event_type.strip(),
            amount_minor=amount_minor,
            currency=currency or "PKR",
            idempotency_key=idempotency_key.strip(),
            created_by=actor,
        )
        return cast(dict[str, Any], result)

    def list_events(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = self._repo.list_charge_events(
            hospital_id=hospital_id, branch_id=branch_id, status=status, offset=offset, limit=limit
        )
        return cast(list[dict[str, Any]], rows), int(total)

    def get_event(self, charge_event_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        r = self._repo.get_charge_event(charge_event_id, hospital_id=hospital_id)
        if r is None:
            return None
        return cast(dict[str, Any], r)

    def mark_billed(
        self,
        charge_event_id: UUID,
        *,
        hospital_id: UUID,
        invoice_id: UUID,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            result = self._repo.mark_billed(
                charge_event_id,
                hospital_id=hospital_id,
                invoice_id=invoice_id,
                expected_version=expected_version,
                billed_by=actor,
            )
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc
        return cast(dict[str, Any], result)

    def void_event(
        self,
        charge_event_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            result = self._repo.void_charge_event(
                charge_event_id,
                hospital_id=hospital_id,
                expected_version=expected_version,
                deleted_by=actor,
            )
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc
        return cast(dict[str, Any], result)


    def create_invoice(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID | None,
        invoice_type: str = "CONSOLIDATED",
        currency: str = "PKR",
        actor: UUID,
    ) -> dict[str, Any]:
        return cast(dict[str, Any], self._repo.create_invoice(
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            invoice_type=invoice_type,
            currency=currency,
            created_by=actor,
        ))

    def add_invoice_item(
        self,
        *,
        invoice_id: UUID,
        charge_event_id: UUID | None = None,
        description: str,
        quantity: int = 1,
        unit_price_minor: int = 0,
        amount_minor: int = 0,
        tax_minor: int = 0,
    ) -> dict[str, Any]:
        return cast(dict[str, Any], self._repo.add_invoice_item(
            invoice_id=invoice_id,
            charge_event_id=charge_event_id,
            description=description,
            quantity=quantity,
            unit_price_minor=unit_price_minor,
            amount_minor=amount_minor,
            tax_minor=tax_minor,
        ))

    def list_invoices(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = self._repo.list_invoices(
            hospital_id=hospital_id, branch_id=branch_id, status=status, offset=offset, limit=limit
        )
        return cast(list[dict[str, Any]], rows), int(total)

    def get_invoice(self, invoice_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        inv = self._repo.get_invoice(invoice_id, hospital_id=hospital_id)
        if inv is None:
            return None
        items = self._repo.get_invoice_items(invoice_id)
        inv["items"] = items
        return cast(dict[str, Any], inv)

    def issue_invoice(
        self,
        invoice_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], self._repo.issue_invoice(
                invoice_id, hospital_id=hospital_id, expected_version=expected_version, issued_by=actor
            ))
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc

    def void_invoice(
        self,
        invoice_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], self._repo.void_invoice(
                invoice_id, hospital_id=hospital_id, expected_version=expected_version, voided_by=actor
            ))
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc


    def create_payment(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        invoice_id: UUID | None = None,
        patient_id: UUID | None = None,
        amount_minor: int,
        payment_method: str = "CASH",
        payment_type: str = "PAYMENT",
        status: str = "COMPLETED",
        reference_no: str | None = None,
        currency: str = "PKR",
        idempotency_key: str | None = None,
        actor: UUID,
    ) -> dict[str, Any]:
        return cast(dict[str, Any], self._repo.create_payment(
            hospital_id=hospital_id,
            branch_id=branch_id,
            invoice_id=invoice_id,
            patient_id=patient_id,
            amount_minor=amount_minor,
            payment_method=payment_method,
            payment_type=payment_type,
            status=status,
            reference_no=reference_no,
            currency=currency,
            idempotency_key=idempotency_key,
            created_by=actor,
        ))

    def list_payments(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        invoice_id: UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = self._repo.list_payments(
            hospital_id=hospital_id, branch_id=branch_id, invoice_id=invoice_id, offset=offset, limit=limit
        )
        return cast(list[dict[str, Any]], rows), int(total)

    def get_payment(self, payment_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        r = self._repo.get_payment(payment_id, hospital_id=hospital_id)
        return cast(dict[str, Any], r) if r is not None else None

    def create_advance(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID,
        amount_minor: int,
        currency: str = "PKR",
        actor: UUID,
    ) -> dict[str, Any]:
        return cast(dict[str, Any], self._repo.create_advance(
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            amount_minor=amount_minor,
            currency=currency,
            created_by=actor,
        ))

    def list_advances(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        patient_id: UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = self._repo.list_advances(
            hospital_id=hospital_id, branch_id=branch_id, patient_id=patient_id, offset=offset, limit=limit
        )
        return cast(list[dict[str, Any]], rows), int(total)

    def get_advance(self, advance_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        r = self._repo.get_advance(advance_id, hospital_id=hospital_id)
        return cast(dict[str, Any], r) if r is not None else None

    def consume_advance(
        self,
        advance_id: UUID,
        *,
        hospital_id: UUID,
        amount_minor: int,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], self._repo.consume_advance(
                advance_id, hospital_id=hospital_id, amount_minor=amount_minor,
                expected_version=expected_version, consumed_by=actor
            ))
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc


    def create_approval_request(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        request_type: str,
        entity_type: str,
        entity_id: UUID | None = None,
        requested_amount_minor: int | None = None,
        reason: str | None = None,
        actor: UUID,
    ) -> dict[str, Any]:
        return cast(dict[str, Any], self._repo.create_approval_request(
            hospital_id=hospital_id,
            branch_id=branch_id,
            request_type=request_type,
            entity_type=entity_type,
            entity_id=entity_id,
            requested_amount_minor=requested_amount_minor,
            reason=reason,
            requested_by=actor,
        ))

    def list_approval_requests(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = self._repo.list_approval_requests(
            hospital_id=hospital_id, branch_id=branch_id, status=status,
            offset=offset, limit=limit,
        )
        return cast(list[dict[str, Any]], rows), int(total)

    def get_approval_request(self, approval_request_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        r = self._repo.get_approval_request(approval_request_id, hospital_id=hospital_id)
        return cast(dict[str, Any], r) if r is not None else None

    def approve_approval_request(
        self,
        approval_request_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
        decision_note: str | None = None,
    ) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], self._repo.approve_approval_request(
                approval_request_id, hospital_id=hospital_id,
                expected_version=expected_version, decided_by=actor,
                decision_note=decision_note,
            ))
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc

    def reject_approval_request(
        self,
        approval_request_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
        decision_note: str | None = None,
    ) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], self._repo.reject_approval_request(
                approval_request_id, hospital_id=hospital_id,
                expected_version=expected_version, decided_by=actor,
                decision_note=decision_note,
            ))
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc

    def cancel_approval_request(
        self,
        approval_request_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], self._repo.cancel_approval_request(
                approval_request_id, hospital_id=hospital_id,
                expected_version=expected_version, decided_by=actor,
            ))
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc

    def list_approval_matrix(
        self,
        *,
        hospital_id: UUID,
        request_type: str | None = None,
    ) -> list[dict[str, Any]]:
        return cast(list[dict[str, Any]], self._repo.list_approval_matrix(
            hospital_id=hospital_id, request_type=request_type,
        ))


    def open_shift(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        cashier_id: UUID,
        opening_float_minor: int,
        currency: str = "PKR",
        actor: UUID,
    ) -> dict[str, Any]:
        return cast(dict[str, Any], self._repo.open_shift(
            hospital_id=hospital_id,
            branch_id=branch_id,
            cashier_id=cashier_id,
            opening_float_minor=opening_float_minor,
            currency=currency,
            opened_by=actor,
        ))

    def list_shifts(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        cashier_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = self._repo.list_shifts(
            hospital_id=hospital_id, branch_id=branch_id, cashier_id=cashier_id,
            status=status, offset=offset, limit=limit,
        )
        return cast(list[dict[str, Any]], rows), int(total)

    def get_shift(self, shift_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        r = self._repo.get_shift(shift_id, hospital_id=hospital_id)
        return cast(dict[str, Any], r) if r is not None else None

    def close_shift(
        self,
        shift_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        closing_float_minor: int | None,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], self._repo.close_shift(
                shift_id, hospital_id=hospital_id,
                expected_version=expected_version,
                closing_float_minor=closing_float_minor,
                closed_by=actor,
            ))
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc

    def reconcile_shift(
        self,
        shift_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        actor: UUID,
    ) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], self._repo.reconcile_shift(
                shift_id, hospital_id=hospital_id,
                expected_version=expected_version, reconciled_by=actor,
            ))
        except ValueError as exc:
            raise AppError("BILL_VERSION_CONFLICT", str(exc), 409) from exc
