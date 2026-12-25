"""PostgreSQL repository for the Phase 4 Pharmacy module.

Every quantity change to `medicine_batches` goes through `adjust_batch_stock`,
which row-locks the batch and appends exactly one `stock_transactions` row in the
same DB transaction (PHAR-006, PRD XMOD-004).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError

from .domain import BatchAvailability, StockAdjustment


def _row_dict(row: Row[Any]) -> dict[str, object]:
    return dict(row._mapping)


class PgPharmacyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _exec(self, sql: str, params: dict[str, Any]) -> Row[Any]:
        return cast(Row[Any], self._session.execute(text(sql), params))

    # -- catalogue -----------------------------------------------------------

    def get_medicine(self, medicine_id: UUID, *, hospital_id: UUID) -> dict[str, object] | None:
        row = self._exec(
            "SELECT * FROM ehospital.medicines WHERE medicine_id = :id AND hospital_id = :h",
            {"id": str(medicine_id), "h": str(hospital_id)},
        ).fetchone()
        return _row_dict(row) if row is not None else None

    def list_medicines(self, *, hospital_id: UUID) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT * FROM ehospital.medicines WHERE hospital_id = :h ORDER BY code",
            {"h": str(hospital_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    def update_medicine(
        self, medicine_id: UUID, *, hospital_id: UUID, expected_version: int, **fields: object
    ) -> dict[str, object]:
        allowed = {"storage_class", "prescription_only", "controlled"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            raise ValueError("no updatable medicine fields supplied")
        assignments = ", ".join(f"{k} = :{k}" for k in updates)
        params: dict[str, Any] = {
            "id": str(medicine_id),
            "h": str(hospital_id),
            "ver": expected_version,
            **updates,
        }
        res = self._exec(
            f"UPDATE ehospital.medicines SET {assignments}, version = version + 1, "  # nosec B608
            "updated_at = now() WHERE medicine_id = :id AND hospital_id = :h "
            "AND version = :ver",
            params,
        )
        if cast(Any, res).rowcount == 0:
            raise ConflictError("medicine was modified concurrently")
        result = self.get_medicine(medicine_id, hospital_id=hospital_id)
        if result is None:
            raise ConflictError("medicine was modified concurrently")
        return result

    def list_units(self, *, hospital_id: UUID) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT * FROM ehospital.medicine_units WHERE hospital_id = :h ORDER BY code",
            {"h": str(hospital_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    def add_unit(
        self, *, hospital_id: UUID, code: str, name: str, actor_id: UUID
    ) -> dict[str, object]:
        unit_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.medicine_units "
            "(unit_id, hospital_id, code, name, created_by) "
            "VALUES (:id, :h, :code, :name, :actor)",
            {
                "id": str(unit_id),
                "h": str(hospital_id),
                "code": code,
                "name": name,
                "actor": str(actor_id),
            },
        )
        row = self._exec(
            "SELECT * FROM ehospital.medicine_units WHERE unit_id = :id", {"id": str(unit_id)}
        ).fetchone()
        if row is None:
            raise RuntimeError("failed to load newly inserted medicine unit")
        return _row_dict(row)

    # -- batches and stock ledger --------------------------------------------

    def lock_batches(
        self, *, medicine_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> list[BatchAvailability]:
        rows = self._exec(
            "SELECT batch_id, batch_no, expiry_date, quantity_on_hand, status "
            "FROM ehospital.medicine_batches "
            "WHERE medicine_id = :m AND hospital_id = :h AND branch_id = :b "
            "ORDER BY expiry_date ASC, batch_id ASC FOR UPDATE",
            {"m": str(medicine_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [
            BatchAvailability(
                batch_id=UUID(str(r._mapping["batch_id"])),
                batch_no=str(r._mapping["batch_no"]),
                expiry_date=r._mapping["expiry_date"],
                on_hand=Decimal(str(r._mapping["quantity_on_hand"])),
                status=str(r._mapping["status"]),
            )
            for r in rows
        ]

    def get_batch(
        self, batch_id: UUID, *, hospital_id: UUID, branch_id: UUID, for_update: bool = False
    ) -> dict[str, object] | None:
        sql = (
            "SELECT * FROM ehospital.medicine_batches "
            "WHERE batch_id = :id AND hospital_id = :h AND branch_id = :b"
        )
        if for_update:
            sql += " FOR UPDATE"
        row = self._exec(
            sql, {"id": str(batch_id), "h": str(hospital_id), "b": str(branch_id)}
        ).fetchone()
        return _row_dict(row) if row is not None else None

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
    ) -> UUID:
        batch_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.medicine_batches "
            "(batch_id, hospital_id, branch_id, medicine_id, batch_no, expiry_date, "
            " quantity_on_hand, unit_cost, status, quarantine_reason, created_by, updated_by) "
            "VALUES (:id, :h, :b, :m, :no, :exp, 0, :cost, :status, :reason, :actor, :actor)",
            {
                "id": str(batch_id),
                "h": str(hospital_id),
                "b": str(branch_id),
                "m": str(medicine_id),
                "no": batch_no,
                "exp": expiry_date,
                "cost": unit_cost,
                "status": status,
                "reason": quarantine_reason,
                "actor": str(actor_id),
            },
        )
        return batch_id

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
    ) -> StockAdjustment:
        """Single choke point for all stock changes; row-locks and writes the ledger."""
        if direction not in ("IN", "OUT") or quantity <= 0:
            raise ValueError("invalid stock movement direction or quantity")
        batch = self.get_batch(
            batch_id, hospital_id=hospital_id, branch_id=branch_id, for_update=True
        )
        if batch is None:
            raise ValueError("medicine batch not found")
        current = Decimal(str(batch["quantity_on_hand"]))
        status = str(batch["status"])
        expiry = batch["expiry_date"]
        if direction == "OUT" and status != "QUARANTINED" and cast(date, expiry) < date.today():
            raise ValueError("expired batch cannot be dispensed")
        new_qty = current + quantity if direction == "IN" else current - quantity
        if new_qty < 0:
            raise ConflictError("insufficient batch stock")
        res = self._exec(
            "UPDATE ehospital.medicine_batches "
            "SET quantity_on_hand = :qty, version = version + 1, updated_at = now(), "
            "    updated_by = :actor, "
            "    status = CASE WHEN :qty = 0 AND status = 'AVAILABLE' THEN 'DEPLETED' "
            "                  ELSE status END "
            "WHERE batch_id = :id AND hospital_id = :h AND branch_id = :b "
            "AND version = :ver",
            {
                "qty": new_qty,
                "actor": str(actor_id),
                "id": str(batch_id),
                "h": str(hospital_id),
                "b": str(branch_id),
                "ver": int(cast(int, batch["version"])),
            },
        )
        if cast(Any, res).rowcount == 0:
            raise ConflictError("batch was modified concurrently")
        tx_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.stock_transactions "
            "(stock_transaction_id, hospital_id, branch_id, medicine_batch_id, source_type, "
            " source_id, quantity_in, quantity_out, reason, performed_by, approved_by, "
            " linked_transaction_id, idempotency_key) "
            "VALUES (:id, :h, :b, :batch, :stype, :sid, :qin, :qout, :reason, :actor, "
            "        :approver, :linked, :key)",
            {
                "id": str(tx_id),
                "h": str(hospital_id),
                "b": str(branch_id),
                "batch": str(batch_id),
                "stype": source_type,
                "sid": str(source_id),
                "qin": quantity if direction == "IN" else Decimal("0"),
                "qout": quantity if direction == "OUT" else Decimal("0"),
                "reason": reason,
                "actor": str(actor_id),
                "approver": str(approved_by) if approved_by else None,
                "linked": str(linked_transaction_id) if linked_transaction_id else None,
                "key": idempotency_key,
            },
        )
        return StockAdjustment(balance=new_qty, transaction_id=tx_id)

    def list_stock_transactions(
        self, *, hospital_id: UUID, branch_id: UUID, limit: int
    ) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT * FROM ehospital.stock_transactions "
            "WHERE hospital_id = :h AND branch_id = :b "
            "ORDER BY occurred_at DESC LIMIT :lim",
            {"h": str(hospital_id), "b": str(branch_id), "lim": limit},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    def get_stock_transaction(
        self, stock_transaction_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None:
        row = self._exec(
            "SELECT * FROM ehospital.stock_transactions "
            "WHERE stock_transaction_id = :id AND hospital_id = :h AND branch_id = :b",
            {"id": str(stock_transaction_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        return _row_dict(row) if row is not None else None

    def all_batch_balances(
        self, *, hospital_id: UUID, branch_id: UUID
    ) -> Sequence[dict[str, object]]:
        rows = self._exec(
            "SELECT b.batch_id, b.quantity_on_hand, "
            "       COALESCE(SUM(t.quantity_in - t.quantity_out), 0) AS ledger_balance "
            "FROM ehospital.medicine_batches b "
            "LEFT JOIN ehospital.stock_transactions t "
            "  ON t.medicine_batch_id = b.batch_id "
            "WHERE b.hospital_id = :h AND b.branch_id = :b "
            "GROUP BY b.batch_id, b.quantity_on_hand",
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    # -- prescriptions -------------------------------------------------------

    def get_prescription(
        self, prescription_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None:
        row = self._exec(
            "SELECT * FROM ehospital.prescriptions "
            "WHERE prescription_id = :id AND hospital_id = :h AND branch_id = :b",
            {"id": str(prescription_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        return _row_dict(row) if row is not None else None

    def list_prescription_items(self, prescription_id: UUID) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT * FROM ehospital.prescription_items WHERE prescription_id = :id "
            "ORDER BY prescription_item_id",
            {"id": str(prescription_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    def dispensed_quantity(self, prescription_item_id: UUID) -> Decimal:
        value = self._exec(
            "SELECT COALESCE(SUM(quantity), 0) FROM ehospital.dispensing_items "
            "WHERE prescription_item_id = :id",
            {"id": str(prescription_item_id)},
        ).scalar_one()
        return Decimal(str(value))

    def patient_allergens(self, patient_id: UUID, *, hospital_id: UUID) -> list[str]:
        rows = self._exec(
            "SELECT allergen FROM ehospital.patient_allergies "
            "WHERE patient_id = :p AND hospital_id = :h ORDER BY allergen",
            {"p": str(patient_id), "h": str(hospital_id)},
        ).fetchall()
        return [str(r[0]) for r in rows]

    def patient_is_deceased(self, patient_id: UUID, *, hospital_id: UUID) -> bool:
        row = self._exec(
            "SELECT deceased_at FROM ehospital.patients WHERE patient_id = :p AND hospital_id = :h",
            {"p": str(patient_id), "h": str(hospital_id)},
        ).fetchone()
        if row is None:
            raise ValueError("patient not found")
        return row[0] is not None

    # -- dispensing ----------------------------------------------------------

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
    ) -> UUID:
        dispensing_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.dispensings "
            "(dispensing_id, hospital_id, branch_id, prescription_id, patient_id, "
            " dispensed_by, verified_by, verified_at, status, allergy_override_reason, "
            " fefo_override_reason) "
            "VALUES (:id, :h, :b, :rx, :p, :disp, :ver, now(), :status, :allergy, :fefo)",
            {
                "id": str(dispensing_id),
                "h": str(hospital_id),
                "b": str(branch_id),
                "rx": str(prescription_id),
                "p": str(patient_id),
                "disp": str(dispensed_by),
                "ver": str(verified_by),
                "status": status,
                "allergy": allergy_override_reason,
                "fefo": fefo_override_reason,
            },
        )
        return dispensing_id

    def insert_dispensing_item(
        self,
        *,
        dispensing_id: UUID,
        prescription_item_id: UUID,
        medicine_id: UUID,
        batch_id: UUID,
        quantity: Decimal,
        fefo_rank: int,
    ) -> None:
        self._exec(
            "INSERT INTO ehospital.dispensing_items "
            "(dispensing_item_id, dispensing_id, prescription_item_id, medicine_id, "
            " batch_id, quantity, fefo_rank, substitution_enabled) "
            "VALUES (:id, :d, :pi, :m, :batch, :qty, :rank, false)",
            {
                "id": str(uuid4()),
                "d": str(dispensing_id),
                "pi": str(prescription_item_id),
                "m": str(medicine_id),
                "batch": str(batch_id),
                "qty": quantity,
                "rank": fefo_rank,
            },
        )

    def get_dispensing(
        self, dispensing_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None:
        row = self._exec(
            "SELECT * FROM ehospital.dispensings "
            "WHERE dispensing_id = :id AND hospital_id = :h AND branch_id = :b",
            {"id": str(dispensing_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        return _row_dict(row) if row is not None else None

    def list_dispensing_queue(
        self, *, hospital_id: UUID, branch_id: UUID
    ) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT p.prescription_id, p.patient_id, p.status, p.valid_from, p.valid_until, "
            "       pt.full_name AS patient_name, "
            "       pi.prescription_item_id, pi.medicine_id, pi.dose, pi.instructions, "
            "       pi.prescribed_quantity, m.generic_name, m.brand_name, "
            "       m.active_ingredient, m.controlled, m.prescription_only, "
            "       COALESCE((SELECT SUM(di.quantity) FROM ehospital.dispensing_items di "
            "                 WHERE di.prescription_item_id = pi.prescription_item_id), 0) "
            "         AS dispensed_quantity "
            "FROM ehospital.prescriptions p "
            "JOIN ehospital.patients pt ON pt.patient_id = p.patient_id "
            "JOIN ehospital.prescription_items pi ON pi.prescription_id = p.prescription_id "
            "JOIN ehospital.medicines m ON m.medicine_id = pi.medicine_id "
            "WHERE p.hospital_id = :h AND p.branch_id = :b AND p.status = 'FINALIZED' "
            "ORDER BY p.prescribed_at DESC, pi.prescription_item_id",
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    # -- purchases / alerts --------------------------------------------------

    def insert_purchase(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        purchase_no: str,
        supplier_name: str,
        actor_id: UUID,
    ) -> UUID:
        purchase_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.pharmacy_purchases "
            "(purchase_id, hospital_id, branch_id, purchase_no, supplier_name, received_by) "
            "VALUES (:id, :h, :b, :no, :supplier, :actor)",
            {
                "id": str(purchase_id),
                "h": str(hospital_id),
                "b": str(branch_id),
                "no": purchase_no,
                "supplier": supplier_name,
                "actor": str(actor_id),
            },
        )
        return purchase_id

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
    ) -> None:
        self._exec(
            "INSERT INTO ehospital.pharmacy_purchase_items "
            "(purchase_item_id, purchase_id, medicine_id, batch_id, batch_no, expiry_date, "
            " quantity, unit_cost) "
            "VALUES (:id, :p, :m, :batch, :no, :exp, :qty, :cost)",
            {
                "id": str(uuid4()),
                "p": str(purchase_id),
                "m": str(medicine_id),
                "batch": str(batch_id),
                "no": batch_no,
                "exp": expiry_date,
                "qty": quantity,
                "cost": unit_cost,
            },
        )

    def list_purchases(self, *, hospital_id: UUID, branch_id: UUID) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT * FROM ehospital.pharmacy_purchases "
            "WHERE hospital_id = :h AND branch_id = :b ORDER BY received_at DESC",
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    def insert_alert(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        alert_type: str,
        medicine_id: UUID | None,
        batch_id: UUID | None,
        message: str,
    ) -> UUID:
        alert_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.pharmacy_alerts "
            "(alert_id, hospital_id, branch_id, alert_type, medicine_id, batch_id, message) "
            "VALUES (:id, :h, :b, :type, :m, :batch, :msg)",
            {
                "id": str(alert_id),
                "h": str(hospital_id),
                "b": str(branch_id),
                "type": alert_type,
                "m": str(medicine_id) if medicine_id else None,
                "batch": str(batch_id) if batch_id else None,
                "msg": message,
            },
        )
        return alert_id

    def list_alerts(self, *, hospital_id: UUID, branch_id: UUID) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT * FROM ehospital.pharmacy_alerts "
            "WHERE hospital_id = :h AND branch_id = :b ORDER BY created_at DESC LIMIT 200",
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    def alert_config(self, *, hospital_id: UUID, branch_id: UUID) -> tuple[Decimal, int]:
        row = self._exec(
            "SELECT low_stock_threshold, near_expiry_days FROM ehospital.pharmacy_alert_config "
            "WHERE hospital_id = :h AND branch_id = :b",
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        if row is None:
            return Decimal("10"), 90
        return Decimal(str(row[0])), int(row[1])

    # -- POS sales -----------------------------------------------------------

    def get_sale_by_idempotency_key(self, idempotency_key: str) -> dict[str, object] | None:
        row = self._exec(
            "SELECT * FROM ehospital.pharmacy_sales WHERE idempotency_key = :key",
            {"key": idempotency_key},
        ).fetchone()
        return _row_dict(row) if row is not None else None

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
    ) -> UUID:
        sale_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.pharmacy_sales "
            "(sale_id, hospital_id, branch_id, sale_no, patient_id, prescription_id, "
            " interim_payment, interim_amount, payment_method, idempotency_key, sold_by) "
            "VALUES (:id, :h, :b, :no, :p, :rx, true, :amt, :method, :key, :actor)",
            {
                "id": str(sale_id),
                "h": str(hospital_id),
                "b": str(branch_id),
                "no": sale_no,
                "p": str(patient_id) if patient_id else None,
                "rx": str(prescription_id) if prescription_id else None,
                "amt": interim_amount,
                "method": payment_method,
                "key": idempotency_key,
                "actor": str(actor_id),
            },
        )
        return sale_id

    def insert_sale_item(
        self,
        *,
        sale_id: UUID,
        medicine_id: UUID,
        batch_id: UUID,
        quantity: Decimal,
        unit_price: Decimal,
        fefo_rank: int,
    ) -> UUID:
        sale_item_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.pharmacy_sale_items "
            "(sale_item_id, sale_id, medicine_id, batch_id, quantity, unit_price, fefo_rank) "
            "VALUES (:id, :s, :m, :batch, :qty, :price, :rank)",
            {
                "id": str(sale_item_id),
                "s": str(sale_id),
                "m": str(medicine_id),
                "batch": str(batch_id),
                "qty": quantity,
                "price": unit_price,
                "rank": fefo_rank,
            },
        )
        return sale_item_id

    def get_sale(
        self, sale_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None:
        row = self._exec(
            "SELECT * FROM ehospital.pharmacy_sales "
            "WHERE sale_id = :id AND hospital_id = :h AND branch_id = :b",
            {"id": str(sale_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        return _row_dict(row) if row is not None else None

    def list_sales(self, *, hospital_id: UUID, branch_id: UUID) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT * FROM ehospital.pharmacy_sales "
            "WHERE hospital_id = :h AND branch_id = :b ORDER BY sold_at DESC LIMIT 200",
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    def get_sale_items(self, sale_id: UUID) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT si.*, m.generic_name, m.brand_name, m.strength, m.dosage_form, "
            "       b.batch_no, b.expiry_date, p.full_name AS patient_name "
            "FROM ehospital.pharmacy_sale_items si "
            "JOIN ehospital.medicines m ON m.medicine_id = si.medicine_id "
            "JOIN ehospital.medicine_batches b ON b.batch_id = si.batch_id "
            "LEFT JOIN ehospital.pharmacy_sales s ON s.sale_id = si.sale_id "
            "LEFT JOIN ehospital.patients p ON p.patient_id = s.patient_id "
            "WHERE si.sale_id = :s ORDER BY si.sale_item_id",
            {"s": str(sale_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

    # -- returns -------------------------------------------------------------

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
    ) -> UUID:
        return_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.sales_returns "
            "(return_id, hospital_id, branch_id, sale_id, sale_item_id, quantity, "
            " quarantine_batch_id, reason, returned_by, stock_transaction_id) "
            "VALUES (:id, :h, :b, :sale, :item, :qty, :qbatch, :reason, :actor, :tx)",
            {
                "id": str(return_id),
                "h": str(hospital_id),
                "b": str(branch_id),
                "sale": str(sale_id),
                "item": str(sale_item_id),
                "qty": quantity,
                "qbatch": str(quarantine_batch_id),
                "reason": reason,
                "actor": str(actor_id),
                "tx": str(stock_transaction_id),
            },
        )
        return return_id

    def get_return(
        self, return_id: UUID, *, hospital_id: UUID, branch_id: UUID
    ) -> dict[str, object] | None:
        row = self._exec(
            "SELECT * FROM ehospital.sales_returns "
            "WHERE return_id = :id AND hospital_id = :h AND branch_id = :b",
            {"id": str(return_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        return _row_dict(row) if row is not None else None

    def list_returns(self, *, hospital_id: UUID, branch_id: UUID) -> list[dict[str, object]]:
        rows = self._exec(
            "SELECT * FROM ehospital.sales_returns "
            "WHERE hospital_id = :h AND branch_id = :b ORDER BY returned_at DESC LIMIT 200",
            {"h": str(hospital_id), "b": str(branch_id)},
        ).fetchall()
        return [_row_dict(r) for r in rows]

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
    ) -> None:
        res = self._exec(
            "UPDATE ehospital.sales_returns "
            "SET resolution = :res, resolved_by = :actor, resolved_at = now(), "
            "    resolution_reason = :reason, stock_transaction_id = :tx "
            "WHERE return_id = :id AND hospital_id = :h AND branch_id = :b "
            "AND resolution = 'PENDING'",
            {
                "res": resolution,
                "actor": str(resolved_by),
                "reason": reason,
                "tx": str(stock_transaction_id),
                "id": str(return_id),
                "h": str(hospital_id),
                "b": str(branch_id),
            },
        )
        if cast(Any, res).rowcount == 0:
            raise ConflictError("return already resolved or not found")

    # -- controlled drugs ----------------------------------------------------

    def last_controlled_balance(
        self, *, hospital_id: UUID, branch_id: UUID, medicine_id: UUID
    ) -> Decimal:
        row = self._exec(
            "SELECT running_balance FROM ehospital.controlled_drug_register "
            "WHERE hospital_id = :h AND branch_id = :b AND medicine_id = :m "
            "ORDER BY recorded_at DESC, register_id DESC LIMIT 1",
            {"h": str(hospital_id), "b": str(branch_id), "m": str(medicine_id)},
        ).fetchone()
        return Decimal(str(row[0])) if row is not None else Decimal("0")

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
    ) -> UUID:
        register_id = uuid4()
        self._exec(
            "INSERT INTO ehospital.controlled_drug_register "
            "(register_id, hospital_id, branch_id, medicine_id, batch_id, movement_type, "
            " quantity_in, quantity_out, running_balance, source_type, source_id, "
            " patient_id, prescription_id, signer_one_id, signer_two_id, "
            " discrepancy, discrepancy_note) "
            "VALUES (:id, :h, :b, :m, :batch, :type, :qin, :qout, :bal, :stype, :sid, "
            "        :p, :rx, :s1, :s2, :disc, :note)",
            {
                "id": str(register_id),
                "h": str(hospital_id),
                "b": str(branch_id),
                "m": str(medicine_id),
                "batch": str(batch_id) if batch_id else None,
                "type": movement_type,
                "qin": quantity_in,
                "qout": quantity_out,
                "bal": running_balance,
                "stype": source_type,
                "sid": str(source_id),
                "p": str(patient_id) if patient_id else None,
                "rx": str(prescription_id) if prescription_id else None,
                "s1": str(signer_one_id),
                "s2": str(signer_two_id),
                "disc": discrepancy,
                "note": discrepancy_note,
            },
        )
        return register_id

    def list_controlled_entries(
        self, *, hospital_id: UUID, branch_id: UUID, medicine_id: UUID | None
    ) -> list[dict[str, object]]:
        sql = (
            "SELECT * FROM ehospital.controlled_drug_register "
            "WHERE hospital_id = :h AND branch_id = :b"
        )
        params: dict[str, Any] = {"h": str(hospital_id), "b": str(branch_id)}
        if medicine_id is not None:
            sql += " AND medicine_id = :m"
            params["m"] = str(medicine_id)
        sql += " ORDER BY recorded_at DESC LIMIT 200"
        rows = self._exec(sql, params).fetchall()
        return [_row_dict(r) for r in rows]

    # -- identity lookups ----------------------------------------------------

    def user_has_permission(self, user_id: UUID, code: str) -> bool:
        value = self._exec(
            "SELECT EXISTS (SELECT 1 FROM ehospital.user_roles ur "
            "JOIN ehospital.role_permissions rp ON rp.role_id = ur.role_id "
            "JOIN ehospital.permissions p ON p.permission_id = rp.permission_id "
            "WHERE ur.user_id = :u AND p.code = :code)",
            {"u": str(user_id), "code": code},
        ).scalar_one()
        return bool(value)

    def user_full_name(self, user_id: UUID) -> str | None:
        row = self._exec(
            "SELECT full_name FROM ehospital.users WHERE user_id = :id", {"id": str(user_id)}
        ).fetchone()
        return str(row[0]) if row is not None else None
