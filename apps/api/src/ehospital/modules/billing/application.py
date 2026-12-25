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