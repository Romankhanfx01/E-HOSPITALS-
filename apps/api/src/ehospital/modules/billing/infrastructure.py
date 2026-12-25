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