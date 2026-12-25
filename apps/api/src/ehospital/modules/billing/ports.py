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