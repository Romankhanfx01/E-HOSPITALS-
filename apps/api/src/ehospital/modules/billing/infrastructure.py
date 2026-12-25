"""PostgreSQL billing repository (Phase 6.1)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


class PostgresBillingRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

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
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.charge_events
                  (hospital_id, branch_id, patient_id, source_module, source_aggregate_id,
                   event_type, amount_minor, currency, idempotency_key, created_by, updated_by)
                VALUES (:h, :b, :p, :sm, :sa, :et, :am, :cur, :key, :cb, :cb)
                ON CONFLICT (idempotency_key) DO NOTHING
                RETURNING charge_event_id, hospital_id, branch_id, patient_id, source_module,
                          source_aggregate_id, event_type, amount_minor, currency, status,
                          idempotency_key, invoice_id, version, created_by, created_at, updated_at
                """
            ),
            {
                "h": hospital_id,
                "b": branch_id,
                "p": patient_id,
                "sm": source_module,
                "sa": source_aggregate_id,
                "et": event_type,
                "am": amount_minor,
                "cur": currency,
                "key": idempotency_key,
                "cb": created_by,
            },
        ).mappings().first()
        if row is None:
            row = self._s.execute(
                text(
                    """
                    SELECT charge_event_id, hospital_id, branch_id, patient_id, source_module,
                           source_aggregate_id, event_type, amount_minor, currency, status,
                           idempotency_key, invoice_id, version, created_by, created_at, updated_at
                    FROM ehospital.charge_events
                    WHERE idempotency_key = :key
                    """
                ),
                {"key": idempotency_key},
            ).mappings().first()
        assert row is not None
        return dict(row)

    def list_charge_events(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        where = ["hospital_id = :h", "deleted_at IS NULL"]
        params: dict[str, Any] = {"h": hospital_id, "off": offset, "lim": limit}
        if branch_id is not None:
            where.append("branch_id = :b")
            params["b"] = branch_id
        if status is not None:
            where.append("status = :st")
            params["st"] = status
        w = " AND ".join(where)
        total = self._s.execute(
            text(f"SELECT count(*) FROM ehospital.charge_events WHERE {w}"), params
        ).scalar_one()
        rows = self._s.execute(
            text(
                f"""
                SELECT charge_event_id, hospital_id, branch_id, patient_id, source_module,
                       source_aggregate_id, event_type, amount_minor, currency, status,
                       idempotency_key, invoice_id, version, created_by, created_at, updated_at
                FROM ehospital.charge_events
                WHERE {w}
                ORDER BY created_at DESC
                OFFSET :off LIMIT :lim
                """
            ),
            params,
        ).mappings().all()
        return [dict(r) for r in rows], int(total)

    def get_charge_event(self, charge_event_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        row = self._s.execute(
            text(
                """
                SELECT charge_event_id, hospital_id, branch_id, patient_id, source_module,
                       source_aggregate_id, event_type, amount_minor, currency, status,
                       idempotency_key, invoice_id, version, created_by, created_at, updated_at,
                       deleted_at
                FROM ehospital.charge_events
                WHERE charge_event_id = :id AND hospital_id = :h
                """
            ),
            {"id": charge_event_id, "h": hospital_id},
        ).mappings().first()
        return dict(row) if row else None

    def mark_billed(
        self,
        charge_event_id: UUID,
        *,
        hospital_id: UUID,
        invoice_id: UUID,
        expected_version: int,
        billed_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.charge_events
                SET status = 'BILLED', invoice_id = :inv, billed_at = now(), billed_by = :bb,
                    version = version + 1, updated_at = now(), updated_by = :bb
                WHERE charge_event_id = :id AND hospital_id = :h
                  AND version = :ev AND deleted_at IS NULL AND status = 'UNBILLED'
                RETURNING charge_event_id, hospital_id, branch_id, patient_id, source_module,
                          source_aggregate_id, event_type, amount_minor, currency, status,
                          idempotency_key, invoice_id, version, created_by, created_at, updated_at
                """
            ),
            {"id": charge_event_id, "h": hospital_id, "inv": invoice_id, "ev": expected_version, "bb": billed_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or not unbilled")
        return dict(row)

    def void_charge_event(
        self,
        charge_event_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        deleted_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.charge_events
                SET status = 'VOID', deleted_at = now(), deleted_by = :db,
                    version = version + 1, updated_at = now(), updated_by = :db
                WHERE charge_event_id = :id AND hospital_id = :h
                  AND version = :ev AND deleted_at IS NULL
                RETURNING charge_event_id, hospital_id, branch_id, patient_id, source_module,
                          source_aggregate_id, event_type, amount_minor, currency, status,
                          idempotency_key, invoice_id, version, created_by, created_at, updated_at,
                          deleted_at, deleted_by
                """
            ),
            {"id": charge_event_id, "h": hospital_id, "ev": expected_version, "db": deleted_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or already deleted")
        return dict(row)


    def create_invoice(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID | None,
        invoice_type: str,
        currency: str,
        created_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.invoices
                  (hospital_id, branch_id, patient_id, invoice_type, currency, created_by, updated_by)
                VALUES (:h, :b, :p, :t, :c, :cb, :cb)
                RETURNING invoice_id, hospital_id, branch_id, patient_id, invoice_type, status,
                          total_minor, discount_minor, tax_minor, amount_paid_minor, currency,
                          version, created_by, created_at, updated_at
                """
            ),
            {"h": hospital_id, "b": branch_id, "p": patient_id, "t": invoice_type, "c": currency, "cb": created_by},
        ).mappings().first()
        assert row is not None
        return dict(row)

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
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.invoice_items
                  (invoice_id, charge_event_id, description, quantity, unit_price_minor, amount_minor, tax_minor)
                VALUES (:inv, :ce, :d, :q, :up, :am, :tx)
                RETURNING invoice_item_id, invoice_id, charge_event_id, description, quantity,
                          unit_price_minor, amount_minor, tax_minor, created_at
                """
            ),
            {"inv": invoice_id, "ce": charge_event_id, "d": description, "q": quantity, "up": unit_price_minor, "am": amount_minor, "tx": tax_minor},
        ).mappings().first()
        assert row is not None
        self._s.execute(
            text(
                """
                UPDATE ehospital.invoices
                SET total_minor = (SELECT COALESCE(SUM(amount_minor),0) FROM ehospital.invoice_items WHERE invoice_id = :inv),
                    tax_minor = (SELECT COALESCE(SUM(tax_minor),0) FROM ehospital.invoice_items WHERE invoice_id = :inv),
                    updated_at = now()
                WHERE invoice_id = :inv
                """
            ),
            {"inv": invoice_id},
        )
        return dict(row)

    def list_invoices(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        where = ["hospital_id = :h", "deleted_at IS NULL"]
        params: dict[str, Any] = {"h": hospital_id, "off": offset, "lim": limit}
        if branch_id is not None:
            where.append("branch_id = :b")
            params["b"] = branch_id
        if status is not None:
            where.append("status = :st")
            params["st"] = status
        w = " AND ".join(where)
        total = self._s.execute(text(f"SELECT count(*) FROM ehospital.invoices WHERE {w}"), params).scalar_one()
        rows = self._s.execute(
            text(f"""
                SELECT invoice_id, hospital_id, branch_id, patient_id, invoice_type, status,
                       total_minor, discount_minor, tax_minor, amount_paid_minor, currency,
                       version, created_by, created_at, updated_at
                FROM ehospital.invoices WHERE {w}
                ORDER BY created_at DESC OFFSET :off LIMIT :lim
            """),
            params,
        ).mappings().all()
        return [dict(r) for r in rows], int(total)

    def get_invoice(self, invoice_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        row = self._s.execute(
            text(
                """
                SELECT invoice_id, hospital_id, branch_id, patient_id, invoice_type, status,
                       total_minor, discount_minor, tax_minor, amount_paid_minor, currency,
                       version, created_by, created_at, updated_at, deleted_at
                FROM ehospital.invoices
                WHERE invoice_id = :id AND hospital_id = :h
                """
            ),
            {"id": invoice_id, "h": hospital_id},
        ).mappings().first()
        return dict(row) if row else None

    def get_invoice_items(self, invoice_id: UUID) -> list[dict[str, Any]]:
        rows = self._s.execute(
            text(
                """
                SELECT invoice_item_id, invoice_id, charge_event_id, description, quantity,
                       unit_price_minor, amount_minor, tax_minor, created_at
                FROM ehospital.invoice_items WHERE invoice_id = :inv
                ORDER BY created_at
                """
            ),
            {"inv": invoice_id},
        ).mappings().all()
        return [dict(r) for r in rows]

    def issue_invoice(
        self,
        invoice_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        issued_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.invoices
                SET status = 'ISSUED', version = version + 1, updated_at = now(), updated_by = :u
                WHERE invoice_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL AND status = 'DRAFT'
                RETURNING invoice_id, hospital_id, branch_id, patient_id, invoice_type, status,
                          total_minor, discount_minor, tax_minor, amount_paid_minor, currency,
                          version, created_by, created_at, updated_at
                """
            ),
            {"id": invoice_id, "h": hospital_id, "ev": expected_version, "u": issued_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or not draft")
        return dict(row)

    def void_invoice(
        self,
        invoice_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        voided_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.invoices
                SET status = 'VOID', deleted_at = now(), deleted_by = :u,
                    version = version + 1, updated_at = now(), updated_by = :u
                WHERE invoice_id = :id AND hospital_id = :h AND version = :ev AND deleted_at IS NULL
                RETURNING invoice_id, hospital_id, branch_id, patient_id, invoice_type, status,
                          total_minor, discount_minor, tax_minor, amount_paid_minor, currency,
                          version, created_by, created_at, updated_at, deleted_at, deleted_by
                """
            ),
            {"id": invoice_id, "h": hospital_id, "ev": expected_version, "u": voided_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or already deleted")
        return dict(row)
