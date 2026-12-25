"""PostgreSQL inventory repository (Phase 6.6)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


class PostgresInventoryRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    # -- suppliers -----------------------------------------------------------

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
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.suppliers
                  (hospital_id, branch_id, supplier_code, name, contact_person,
                   phone, email, address, status, created_at, updated_at)
                VALUES (:h, :b, :sc, :nm, :cp, :ph, :em, :addr, :st, now(), now())
                RETURNING supplier_id, hospital_id, branch_id, supplier_code, name,
                          contact_person, phone, email, address, status, created_at, updated_at
                """
            ),
            {
                "h": hospital_id,
                "b": branch_id,
                "sc": supplier_code,
                "nm": name,
                "cp": contact_person,
                "ph": phone,
                "em": email,
                "addr": address,
                "st": status,
            },
        ).mappings().first()
        assert row is not None
        return dict(row)

    def list_suppliers(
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
            text(f"SELECT count(*) FROM ehospital.suppliers WHERE {w}"), params
        ).scalar_one()
        rows = self._s.execute(
            text(
                f"""
                SELECT supplier_id, hospital_id, branch_id, supplier_code, name,
                       contact_person, phone, email, address, status, created_at, updated_at
                FROM ehospital.suppliers WHERE {w}
                ORDER BY created_at DESC OFFSET :off LIMIT :lim
                """
            ),
            params,
        ).mappings().all()
        return [dict(r) for r in rows], int(total)

    def get_supplier(self, supplier_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        row = self._s.execute(
            text(
                """
                SELECT supplier_id, hospital_id, branch_id, supplier_code, name,
                       contact_person, phone, email, address, status, created_at, updated_at,
                       deleted_at
                FROM ehospital.suppliers
                WHERE supplier_id = :id AND hospital_id = :h
                """
            ),
            {"id": supplier_id, "h": hospital_id},
        ).mappings().first()
        return dict(row) if row else None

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
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.suppliers
                SET name = COALESCE(:nm, name),
                    contact_person = COALESCE(:cp, contact_person),
                    phone = COALESCE(:ph, phone),
                    email = COALESCE(:em, email),
                    address = COALESCE(:addr, address),
                    status = COALESCE(:st, status),
                    version = version + 1,
                    updated_at = now(),
                    updated_by = :ub
                WHERE supplier_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL
                RETURNING supplier_id, hospital_id, branch_id, supplier_code, name,
                          contact_person, phone, email, address, status, version,
                          created_at, updated_at
                """
            ),
            {
                "id": supplier_id,
                "h": hospital_id,
                "ev": expected_version,
                "nm": name,
                "cp": contact_person,
                "ph": phone,
                "em": email,
                "addr": address,
                "st": status,
                "ub": updated_by,
            },
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or supplier not found")
        return dict(row)

    def delete_supplier(
        self,
        supplier_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        deleted_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.suppliers
                SET deleted_at = now(),
                    deleted_by = :db,
                    version = version + 1,
                    updated_at = now(),
                    updated_by = :db
                WHERE supplier_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL
                RETURNING supplier_id, hospital_id, branch_id, supplier_code, name,
                          status, version, deleted_at
                """
            ),
            {"id": supplier_id, "h": hospital_id, "ev": expected_version, "db": deleted_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or supplier not found")
        return dict(row)

    # -- goods receipts ------------------------------------------------------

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
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.goods_receipts
                  (hospital_id, branch_id, receipt_no, supplier_id, supplier_name,
                   purchase_order_no, currency, received_by, status, version)
                VALUES (:h, :b, :rn, :sid, :snm, :pon, :cur, :rb, 'DRAFT', 1)
                RETURNING receipt_id, hospital_id, branch_id, receipt_no, supplier_id,
                          supplier_name, purchase_order_no, status, currency,
                          total_amount_minor, received_by, received_at, posted_at,
                          version, created_at, updated_at
                """
            ),
            {
                "h": hospital_id,
                "b": branch_id,
                "rn": receipt_no,
                "sid": supplier_id,
                "snm": supplier_name,
                "pon": purchase_order_no,
                "cur": currency,
                "rb": received_by,
            },
        ).mappings().first()
        assert row is not None
        return dict(row)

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
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                INSERT INTO ehospital.goods_receipt_items
                  (receipt_id, medicine_id, batch_id, batch_no, expiry_date,
                   quantity, unit_cost_minor, line_amount_minor)
                VALUES (:rid, :mid, :bid, :bno, :exp, :qty, :uc, :lam)
                RETURNING item_id, receipt_id, medicine_id, batch_id, batch_no,
                          expiry_date, quantity, unit_cost_minor, line_amount_minor, created_at
                """
            ),
            {
                "rid": receipt_id,
                "mid": medicine_id,
                "bid": batch_id,
                "bno": batch_no,
                "exp": expiry_date,
                "qty": quantity,
                "uc": unit_cost_minor,
                "lam": line_amount_minor,
            },
        ).mappings().first()
        assert row is not None
        return dict(row)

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
        where = ["hospital_id = :h", "deleted_at IS NULL"]
        params: dict[str, Any] = {"h": hospital_id, "off": offset, "lim": limit}
        if branch_id is not None:
            where.append("branch_id = :b")
            params["b"] = branch_id
        if supplier_id is not None:
            where.append("supplier_id = :sid")
            params["sid"] = supplier_id
        if status is not None:
            where.append("status = :st")
            params["st"] = status
        w = " AND ".join(where)
        total = self._s.execute(
            text(f"SELECT count(*) FROM ehospital.goods_receipts WHERE {w}"), params
        ).scalar_one()
        rows = self._s.execute(
            text(
                f"""
                SELECT receipt_id, hospital_id, branch_id, receipt_no, supplier_id,
                       supplier_name, purchase_order_no, status, currency,
                       total_amount_minor, received_by, received_at, posted_at,
                       version, created_at, updated_at
                FROM ehospital.goods_receipts WHERE {w}
                ORDER BY created_at DESC OFFSET :off LIMIT :lim
                """
            ),
            params,
        ).mappings().all()
        return [dict(r) for r in rows], int(total)

    def get_goods_receipt(self, receipt_id: UUID, *, hospital_id: UUID) -> dict[str, Any] | None:
        row = self._s.execute(
            text(
                """
                SELECT receipt_id, hospital_id, branch_id, receipt_no, supplier_id,
                       supplier_name, purchase_order_no, status, currency,
                       total_amount_minor, received_by, received_at, posted_at,
                       version, created_at, updated_at, deleted_at
                FROM ehospital.goods_receipts
                WHERE receipt_id = :id AND hospital_id = :h
                """
            ),
            {"id": receipt_id, "h": hospital_id},
        ).mappings().first()
        return dict(row) if row else None

    def list_goods_receipt_items(self, receipt_id: UUID) -> list[dict[str, Any]]:
        rows = self._s.execute(
            text(
                """
                SELECT item_id, receipt_id, medicine_id, batch_id, batch_no, expiry_date,
                       quantity, unit_cost_minor, line_amount_minor, created_at
                FROM ehospital.goods_receipt_items
                WHERE receipt_id = :rid
                ORDER BY created_at
                """
            ),
            {"rid": receipt_id},
        ).mappings().all()
        return [dict(r) for r in rows]

    def post_goods_receipt(
        self,
        receipt_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        posted_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.goods_receipts
                SET status = 'POSTED',
                    posted_at = now(),
                    version = version + 1,
                    updated_at = now(),
                    updated_by = :pb
                WHERE receipt_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL AND status IN ('DRAFT', 'RECEIVED')
                RETURNING receipt_id, hospital_id, branch_id, receipt_no, supplier_id,
                          supplier_name, purchase_order_no, status, currency,
                          total_amount_minor, received_by, received_at, posted_at,
                          version, created_at, updated_at
                """
            ),
            {"id": receipt_id, "h": hospital_id, "ev": expected_version, "pb": posted_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or receipt not postable")
        return dict(row)

    def void_goods_receipt(
        self,
        receipt_id: UUID,
        *,
        hospital_id: UUID,
        expected_version: int,
        voided_by: UUID,
    ) -> dict[str, Any]:
        row = self._s.execute(
            text(
                """
                UPDATE ehospital.goods_receipts
                SET status = 'VOID',
                    version = version + 1,
                    updated_at = now(),
                    updated_by = :vb
                WHERE receipt_id = :id AND hospital_id = :h AND version = :ev
                  AND deleted_at IS NULL AND status IN ('DRAFT', 'POSTED')
                RETURNING receipt_id, hospital_id, branch_id, receipt_no, supplier_id,
                          supplier_name, purchase_order_no, status, currency,
                          total_amount_minor, received_by, received_at, posted_at,
                          version, created_at, updated_at
                """
            ),
            {"id": receipt_id, "h": hospital_id, "ev": expected_version, "vb": voided_by},
        ).mappings().first()
        if row is None:
            raise ValueError("version conflict or receipt not voidable")
        return dict(row)
