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
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.payments
                  (hospital_id, branch_id, invoice_id, patient_id, amount_minor, payment_method,
                   payment_type, status, reference_no, currency, idempotency_key, created_by, updated_by)
                VALUES (:h, :b, :inv, :p, :am, :pm, :pt, :st, :ref, :cur, :key, :cb, :cb)
                RETURNING payment_id, hospital_id, branch_id, invoice_id, patient_id, amount_minor,
                          payment_method, payment_type, status, reference_no, currency,
                          version, created_by, created_at, updated_at
                """
            ),
            {"h": hospital_id, "b": branch_id, "inv": invoice_id, "p": patient_id, "am": amount_minor,
             "pm": payment_method, "pt": payment_type, "st": status, "ref": reference_no,
             "cur": currency, "key": idempotency_key, "cb": created_by},
        ).mappings().first()
        assert row is not None
        # update invoice amount_paid if invoice linked
        if invoice_id is not None and status == "COMPLETED":
            self._s.execute(
                text(
                    """
                    UPDATE ehospital.invoices
                    SET amount_paid_minor = amount_paid_minor + :am,
                        status = CASE WHEN amount_paid_minor + :am >= total_minor THEN 'PAID' ELSE 'PARTIAL' END,
                        updated_at = now()
                    WHERE invoice_id = :inv
                    """
                ),
                {"inv": invoice_id, "am": amount_minor},
            )
        return dict(row)

    def list_payments(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        invoice_id: UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        where = ["hospital_id = :h", "deleted_at IS NULL"]
        params: dict[str, Any] = {"h": hospital_id, "off": offset, "lim": limit}
        if branch_id is not None:
            where.append("branch_id = :b")
            params["b"] = branch_id
        if invoice_id is not None:
            where.append("invoice_id = :inv")
            params["inv"] = invoice_id
        w = " AND ".join(where)
        total = self._s.execute(text(f"SELECT count(*) FROM ehospital.payments WHERE {w}"), params).scalar_one()
        rows = self._s.execute(
            text(f"""
                SELECT payment_id, hospital_id, branch_id, invoice_id, patient_id, amount_minor,
                       payment_method, payment_type, status, reference_no, currency,
                       version, created_by, created_at, updated_at
                FROM ehospital.payments WHERE {w}
                ORDER BY created_at DESC OFFSET :off LIMIT :lim
            """),
            params,
        ).mappings().all()
        return [dict(r) for r in rows], int(total)

    def get_payment(self, payment_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        row = self._s.execute(
            text(
                """
                SELECT payment_id, hospital_id, branch_id, invoice_id, patient_id, amount_minor,
                       payment_method, payment_type, status, reference_no, currency,
                       version, created_by, created_at, updated_at, deleted_at
                FROM ehospital.payments
                WHERE payment_id = :id AND hospital_id = :h
                """
            ),
            {"id": payment_id, "h": hospital_id},
        ).mappings().first()
        return dict(row) if row else None

    def create_advance(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID,
        amount_minor: int,
        currency: str,
        created_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.advances
                  (hospital_id, branch_id, patient_id, amount_minor, balance_minor, currency, created_by, updated_by)
                VALUES (:h, :b, :p, :am, :am, :cur, :cb, :cb)
                RETURNING advance_id, hospital_id, branch_id, patient_id, amount_minor, balance_minor,
                          status, currency, version, created_by, created_at, updated_at
                """
            ),
            {"h": hospital_id, "b": branch_id, "p": patient_id, "am": amount_minor, "cur": currency, "cb": created_by},
        ).mappings().first()
        assert row is not None
        return dict(row)

    def list_advances(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
        patient_id: UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        where = ["hospital_id = :h", "deleted_at IS NULL"]
        params: dict[str, Any] = {"h": hospital_id, "off": offset, "lim": limit}
        if branch_id is not None:
            where.append("branch_id = :b")
            params["b"] = branch_id
        if patient_id is not None:
            where.append("patient_id = :p")
            params["p"] = patient_id
        w = " AND ".join(where)
        total = self._s.execute(text(f"SELECT count(*) FROM ehospital.advances WHERE {w}"), params).scalar_one()
        rows = self._s.execute(
            text(f"""
                SELECT advance_id, hospital_id, branch_id, patient_id, amount_minor, balance_minor,
                       status, currency, version, created_by, created_at, updated_at
                FROM ehospital.advances WHERE {w}
                ORDER BY created_at DESC OFFSET :off LIMIT :lim
            """),
            params,
        ).mappings().all()
        return [dict(r) for r in rows], int(total)

    def get_advance(self, advance_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        row = self._s.execute(
            text(
                """
                SELECT advance_id, hospital_id, branch_id, patient_id, amount_minor, balance_minor,
                       status, currency, version, created_by, created_at, updated_at, deleted_at
                FROM ehospital.advances
                WHERE advance_id = :id AND hospital_id = :h
                """
            ),
            {"id": advance_id, "h": hospital_id},
        ).mappings().first()
        return dict(row) if row else None

    def consume_advance(
        self,
        advance_id: UUID,
        *,
        hospital_id: UUID,
        amount_minor: int,
        expected_version: int,
        consumed_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.advances
                SET balance_minor = balance_minor - :am,
                    status = CASE WHEN balance_minor - :am <= 0 THEN 'CONSUMED' ELSE status END,
                    version = version + 1, updated_at = now(), updated_by = :u
                WHERE advance_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL AND balance_minor >= :am
                RETURNING advance_id, hospital_id, branch_id, patient_id, amount_minor, balance_minor,
                          status, currency, version, created_by, created_at, updated_at
                """
            ),
            {"id": advance_id, "h": hospital_id, "am": amount_minor, "ev": expected_version, "u": consumed_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or insufficient balance")
        return dict(row)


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
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.approval_requests
                  (hospital_id, branch_id, request_type, entity_type, entity_id,
                   requested_amount_minor, reason, requested_by, status, version)
                VALUES (:h, :b, :rt, :et, :eid, :ram, :rsn, :rb, 'PENDING', 1)
                RETURNING approval_request_id, hospital_id, branch_id, request_type, entity_type,
                          entity_id, requested_amount_minor, status, requested_by, approved_by,
                          rejected_by, reason, decision_note, version, created_at, updated_at
                """
            ),
            {"h": hospital_id, "b": branch_id, "rt": request_type, "et": entity_type, "eid": entity_id,
             "ram": requested_amount_minor, "rsn": reason, "rb": requested_by},
        ).mappings().first()
        assert row is not None
        return dict(row)

    def list_approval_requests(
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
            text(f"SELECT count(*) FROM ehospital.approval_requests WHERE {w}"), params
        ).scalar_one()
        rows = self._s.execute(
            text(f"""
                SELECT approval_request_id, hospital_id, branch_id, request_type, entity_type,
                       entity_id, requested_amount_minor, status, requested_by, approved_by,
                       rejected_by, reason, decision_note, version, created_at, updated_at, decided_at
                FROM ehospital.approval_requests WHERE {w}
                ORDER BY created_at DESC OFFSET :off LIMIT :lim
            """),
            params,
        ).mappings().all()
        return [dict(r) for r in rows], int(total)

    def get_approval_request(self, approval_request_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        row = self._s.execute(
            text(
                """
                SELECT approval_request_id, hospital_id, branch_id, request_type, entity_type,
                       entity_id, requested_amount_minor, status, requested_by, approved_by,
                       rejected_by, reason, decision_note, version, created_at, updated_at, decided_at,
                       deleted_at
                FROM ehospital.approval_requests
                WHERE approval_request_id = :id AND hospital_id = :h
                """
            ),
            {"id": approval_request_id, "h": hospital_id},
        ).mappings().first()
        return dict(row) if row else None

    def approve_approval_request(
        self,
        approval_request_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        decided_by: UUID,
        decision_note: str | None,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.approval_requests
                SET status = 'APPROVED', approved_by = :db, decision_note = :dn,
                    decided_at = now(), version = version + 1, updated_at = now(), updated_by = :db
                WHERE approval_request_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL AND status = 'PENDING'
                RETURNING approval_request_id, hospital_id, branch_id, request_type, entity_type,
                          entity_id, requested_amount_minor, status, requested_by, approved_by,
                          rejected_by, reason, decision_note, version, created_at, updated_at, decided_at
                """
            ),
            {"id": approval_request_id, "h": hospital_id, "ev": expected_version,
             "db": decided_by, "dn": decision_note},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or not pending")
        return dict(row)

    def reject_approval_request(
        self,
        approval_request_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        decided_by: UUID,
        decision_note: str | None,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.approval_requests
                SET status = 'REJECTED', rejected_by = :db, decision_note = :dn,
                    decided_at = now(), version = version + 1, updated_at = now(), updated_by = :db
                WHERE approval_request_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL AND status = 'PENDING'
                RETURNING approval_request_id, hospital_id, branch_id, request_type, entity_type,
                          entity_id, requested_amount_minor, status, requested_by, approved_by,
                          rejected_by, reason, decision_note, version, created_at, updated_at, decided_at
                """
            ),
            {"id": approval_request_id, "h": hospital_id, "ev": expected_version,
             "db": decided_by, "dn": decision_note},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or not pending")
        return dict(row)

    def cancel_approval_request(
        self,
        approval_request_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        decided_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.approval_requests
                SET status = 'CANCELLED', rejected_by = :db,
                    version = version + 1, updated_at = now(), updated_by = :db
                WHERE approval_request_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL AND status = 'PENDING'
                RETURNING approval_request_id, hospital_id, branch_id, request_type, entity_type,
                          entity_id, requested_amount_minor, status, requested_by, approved_by,
                          rejected_by, reason, decision_note, version, created_at, updated_at, decided_at
                """
            ),
            {"id": approval_request_id, "h": hospital_id, "ev": expected_version,
             "db": decided_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or not pending")
        return dict(row)

    def list_approval_matrix(
        self,
        *,
        hospital_id: UUID,
        request_type: str | None = None,
    ) -> list[dict[str, Any]]:
        where = ["hospital_id = :h", "is_active = true"]
        params: dict[str, Any] = {"h": hospital_id}
        if request_type is not None:
            where.append("request_type = :rt")
            params["rt"] = request_type
        w = " AND ".join(where)
        rows = self._s.execute(
            text(f"""
                SELECT matrix_id, hospital_id, request_type, min_amount_minor, max_amount_minor,
                       required_role, is_active, created_at, updated_at
                FROM ehospital.approval_matrix WHERE {w}
                ORDER BY request_type, min_amount_minor
            """),
            params,
        ).mappings().all()
        return [dict(r) for r in rows]


    def open_shift(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        cashier_id: UUID,
        opening_float_minor: int,
        currency: str,
        opened_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.cashier_shifts
                  (hospital_id, branch_id, cashier_id, opening_float_minor, currency, created_by, updated_by)
                VALUES (:h, :b, :c, :of, :cur, :cb, :cb)
                RETURNING shift_id, hospital_id, branch_id, cashier_id, opening_float_minor,
                          closing_float_minor, expected_closing_minor, variance_minor, status,
                          currency, opened_at, closed_at, version, created_at, updated_at
                """
            ),
            {"h": hospital_id, "b": branch_id, "c": cashier_id, "of": opening_float_minor,
             "cur": currency, "cb": opened_by},
        ).mappings().first()
        assert row is not None
        return dict(row)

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
        where = ["hospital_id = :h", "deleted_at IS NULL"]
        params: dict[str, Any] = {"h": hospital_id, "off": offset, "lim": limit}
        if branch_id is not None:
            where.append("branch_id = :b")
            params["b"] = branch_id
        if cashier_id is not None:
            where.append("cashier_id = :c")
            params["c"] = cashier_id
        if status is not None:
            where.append("status = :st")
            params["st"] = status
        w = " AND ".join(where)
        total = self._s.execute(
            text(f"SELECT count(*) FROM ehospital.cashier_shifts WHERE {w}"), params
        ).scalar_one()
        rows = self._s.execute(
            text(f"""
                SELECT shift_id, hospital_id, branch_id, cashier_id, opening_float_minor,
                       closing_float_minor, expected_closing_minor, variance_minor, status,
                       currency, opened_at, closed_at, version, created_at, updated_at
                FROM ehospital.cashier_shifts WHERE {w}
                ORDER BY created_at DESC OFFSET :off LIMIT :lim
            """),
            params,
        ).mappings().all()
        return [dict(r) for r in rows], int(total)

    def get_shift(self, shift_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        row = self._s.execute(
            text(
                """
                SELECT shift_id, hospital_id, branch_id, cashier_id, opening_float_minor,
                       closing_float_minor, expected_closing_minor, variance_minor, status,
                       currency, opened_at, closed_at, version, created_at, updated_at, deleted_at
                FROM ehospital.cashier_shifts
                WHERE shift_id = :id AND hospital_id = :h
                """
            ),
            {"id": shift_id, "h": hospital_id},
        ).mappings().first()
        return dict(row) if row else None

    def close_shift(
        self,
        shift_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        closing_float_minor: int | None,
        closed_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.cashier_shifts
                SET status = 'CLOSED', closing_float_minor = :cf,
                    closed_at = now(), version = version + 1,
                    updated_at = now(), updated_by = :cb
                WHERE shift_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL AND status = 'OPEN'
                RETURNING shift_id, hospital_id, branch_id, cashier_id, opening_float_minor,
                          closing_float_minor, expected_closing_minor, variance_minor, status,
                          currency, opened_at, closed_at, version, created_at, updated_at
                """
            ),
            {"id": shift_id, "h": hospital_id, "ev": expected_version,
             "cf": closing_float_minor, "cb": closed_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or not open")
        return dict(row)

    def reconcile_shift(
        self,
        shift_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        reconciled_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.cashier_shifts
                SET status = 'RECONCILED', version = version + 1,
                    updated_at = now(), updated_by = :rb
                WHERE shift_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL AND status = 'CLOSED'
                RETURNING shift_id, hospital_id, branch_id, cashier_id, opening_float_minor,
                          closing_float_minor, expected_closing_minor, variance_minor, status,
                          currency, opened_at, closed_at, version, created_at, updated_at
                """
            ),
            {"id": shift_id, "h": hospital_id, "ev": expected_version, "rb": reconciled_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or not closed")
        return dict(row)
