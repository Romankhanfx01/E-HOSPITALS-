"""Application services for Phase 4 Pharmacy (PHAR-001..012, ADR-006/007)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, cast
from uuid import UUID, uuid4

from ehospital.shared.audit import AuditEvent, AuditWriter
from ehospital.shared.correlation import get_correlation_id
from ehospital.shared.errors import ConflictError, NotFoundError

from .domain import (
    FefoAllocation,
    allergy_warnings,
    assert_dispensing_window,
    controlled_running_balance,
    fefo_allocations,
    partial_fill_state,
)
from .ports import PharmacyRepository


@dataclass(frozen=True, slots=True)
class PurchaseItemInput:
    medicine_id: UUID
    batch_no: str
    expiry_date: date
    quantity: Decimal
    unit_cost: Decimal


@dataclass(frozen=True, slots=True)
class DispenseItemInput:
    prescription_item_id: UUID
    quantity: Decimal
    batch_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class SaleItemInput:
    medicine_id: UUID
    quantity: Decimal
    unit_price: Decimal


class PharmacyService:
    def __init__(self, repo: PharmacyRepository, audit: AuditWriter) -> None:
        self._repo = repo
        self._audit = audit

    def _event(
        self,
        *,
        actor_id: UUID,
        action: str,
        entity_type: str,
        entity_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
        reason: str | None = None,
    ) -> None:
        self._audit.append(
            AuditEvent(
                actor=str(actor_id),
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                before=before,
                after=after,
                reason=reason,
                correlation_id=get_correlation_id() or str(uuid4()),
                hospital_id=hospital_id,
                branch_id=branch_id,
            )
        )

    def _require_approver(self, user_id: UUID, code: str) -> None:
        if not self._repo.user_has_permission(user_id, code):
            raise ConflictError(f"second signer lacks required permission: {code}")

    def _unique_key(self, prefix: str, entity_id: UUID) -> str:
        return f"{prefix}:{entity_id}"[:120]

    # -- catalogue extension -------------------------------------------------

    def add_unit(
        self, *, hospital_id: UUID, branch_id: UUID, code: str, name: str, actor_id: UUID
    ) -> dict[str, object]:
        if not code.strip() or not name.strip():
            raise ValueError("unit code and name are required")
        unit = self._repo.add_unit(
            hospital_id=hospital_id, code=code.strip().upper(), name=name.strip(), actor_id=actor_id
        )
        self._event(
            actor_id=actor_id,
            action="pharmacy:medicine_unit_create",
            entity_type="medicine_unit",
            entity_id=UUID(str(unit["unit_id"])),
            hospital_id=hospital_id,
            branch_id=branch_id,
            after={"code": unit["code"], "name": unit["name"]},
        )
        return unit

    def update_medicine(
        self,
        medicine_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
        expected_version: int,
        storage_class: str | None = None,
        prescription_only: bool | None = None,
        controlled: bool | None = None,
    ) -> dict[str, object]:
        fields: dict[str, object] = {}
        if storage_class is not None:
            if storage_class.strip().upper() not in (
                "AMBIENT",
                "COOL",
                "REFRIGERATED",
                "CONTROLLED",
            ):
                raise ValueError("invalid storage class")
            fields["storage_class"] = storage_class.strip().upper()
        if prescription_only is not None:
            fields["prescription_only"] = prescription_only
        if controlled is not None:
            fields["controlled"] = controlled
        medicine = self._repo.update_medicine(
            medicine_id,
            hospital_id=hospital_id,
            expected_version=expected_version,
            **fields,
        )
        self._event(
            actor_id=actor_id,
            action="pharmacy:medicine_update",
            entity_type="medicine",
            entity_id=medicine_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            after=fields,
        )
        return medicine

    def quarantine_batch(
        self,
        batch_id: UUID,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
        reason: str,
    ) -> dict[str, object]:
        reason = reason.strip()
        if not reason:
            raise ValueError("quarantine reason is required")
        batch = self._repo.get_batch(
            batch_id, hospital_id=hospital_id, branch_id=branch_id, for_update=True
        )
        if batch is None:
            raise NotFoundError("medicine batch not found")
        if str(batch["status"]) == "QUARANTINED":
            raise ConflictError("batch is already quarantined")
        cast(Any, self._repo)._exec(  # noqa: SLF001 - same-module infrastructure choke point
            "UPDATE ehospital.medicine_batches SET status = 'QUARANTINED', "
            "quarantine_reason = :reason, version = version + 1, "
            "updated_at = now(), updated_by = :actor "
            "WHERE batch_id = :id AND hospital_id = :h AND branch_id = :b",
            {
                "reason": reason,
                "actor": str(actor_id),
                "id": str(batch_id),
                "h": str(hospital_id),
                "b": str(branch_id),
            },
        )
        if cast(date, batch["expiry_date"]) < date.today():
            self._repo.insert_alert(
                hospital_id=hospital_id,
                branch_id=branch_id,
                alert_type="EXPIRED",
                medicine_id=UUID(str(batch["medicine_id"])),
                batch_id=batch_id,
                message="Expired medicine batch quarantined",
            )
        self._event(
            actor_id=actor_id,
            action="pharmacy:batch_quarantine",
            entity_type="medicine_batch",
            entity_id=batch_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            before={"status": batch["status"]},
            after={"status": "QUARANTINED"},
            reason=reason,
        )
        return {"batch_id": batch_id, "status": "QUARANTINED", "quarantine_reason": reason}

    def receive_purchase(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
        purchase_no: str,
        supplier_name: str,
        items: list[PurchaseItemInput],
        second_signer_id: UUID | None = None,
    ) -> dict[str, object]:
        if not purchase_no.strip() or not supplier_name.strip() or not items:
            raise ValueError("purchase_no, supplier_name and items are required")
        today = date.today()
        for item in items:
            if item.quantity <= 0 or item.unit_cost < 0:
                raise ValueError("purchase quantity must be positive and unit cost non-negative")
            if item.expiry_date < today:
                raise ValueError("expired stock cannot be received")
            if not item.batch_no.strip():
                raise ValueError("batch number is required")
            medicine = self._repo.get_medicine(item.medicine_id, hospital_id=hospital_id)
            if medicine is None:
                raise NotFoundError("medicine not found")
        purchase_id = self._repo.insert_purchase(
            hospital_id=hospital_id,
            branch_id=branch_id,
            purchase_no=purchase_no.strip(),
            supplier_name=supplier_name.strip(),
            actor_id=actor_id,
        )
        for item in items:
            batch_id = self._repo.insert_batch(
                hospital_id=hospital_id,
                branch_id=branch_id,
                medicine_id=item.medicine_id,
                batch_no=item.batch_no.strip(),
                expiry_date=item.expiry_date,
                unit_cost=item.unit_cost,
                status="AVAILABLE",
                actor_id=actor_id,
            )
            adjustment = self._repo.adjust_batch_stock(
                batch_id,
                hospital_id=hospital_id,
                branch_id=branch_id,
                direction="IN",
                quantity=item.quantity,
                source_type="PHARMACY_PURCHASE",
                source_id=purchase_id,
                actor_id=actor_id,
                idempotency_key=self._unique_key("purchase", batch_id),
                reason="pharmacy purchase receipt (ADR-006)",
            )
            self._repo.insert_purchase_item(
                purchase_id=purchase_id,
                medicine_id=item.medicine_id,
                batch_id=batch_id,
                batch_no=item.batch_no.strip(),
                expiry_date=item.expiry_date,
                quantity=item.quantity,
                unit_cost=item.unit_cost,
            )
            self._check_batch_alerts(
                batch_id=batch_id,
                medicine_id=item.medicine_id,
                expiry_date=item.expiry_date,
                balance=adjustment.balance,
                hospital_id=hospital_id,
                branch_id=branch_id,
            )
            medicine = self._repo.get_medicine(item.medicine_id, hospital_id=hospital_id)
            if medicine is not None and bool(medicine["controlled"]):
                if second_signer_id is None or second_signer_id == actor_id:
                    raise ValueError(
                        "controlled medicine receipt requires a distinct second signer"
                    )
                self._require_approver(second_signer_id, "pharmacy:controlled_approve")
                if self._repo.user_full_name(second_signer_id) is None:
                    raise ValueError("second signer must be a named user")
                previous = self._repo.last_controlled_balance(
                    hospital_id=hospital_id, branch_id=branch_id, medicine_id=item.medicine_id
                )
                balance = controlled_running_balance(previous, item.quantity, Decimal("0"))
                self._repo.insert_controlled_entry(
                    hospital_id=hospital_id,
                    branch_id=branch_id,
                    medicine_id=item.medicine_id,
                    batch_id=batch_id,
                    movement_type="RECEIPT",
                    quantity_in=item.quantity,
                    quantity_out=Decimal("0"),
                    running_balance=balance,
                    source_type="PHARMACY_PURCHASE",
                    source_id=purchase_id,
                    patient_id=None,
                    prescription_id=None,
                    signer_one_id=actor_id,
                    signer_two_id=second_signer_id,
                    discrepancy=False,
                    discrepancy_note=None,
                )
        self._event(
            actor_id=actor_id,
            action="pharmacy:purchase_receive",
            entity_type="pharmacy_purchase",
            entity_id=purchase_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            after={"purchase_no": purchase_no.strip(), "item_count": len(items)},
        )
        return {"purchase_id": purchase_id, "status": "RECEIVED", "item_count": len(items)}

    def _check_batch_alerts(
        self,
        *,
        batch_id: UUID,
        medicine_id: UUID,
        expiry_date: date,
        balance: Decimal,
        hospital_id: UUID,
        branch_id: UUID,
    ) -> None:
        threshold, near_days = self._repo.alert_config(hospital_id=hospital_id, branch_id=branch_id)
        today = date.today()
        existing = self._repo.list_alerts(hospital_id=hospital_id, branch_id=branch_id)
        seen = {(str(a["alert_type"]), str(a["batch_id"] or "")) for a in existing}
        if balance <= threshold and ("LOW_STOCK", str(batch_id)) not in seen:
            self._repo.insert_alert(
                hospital_id=hospital_id,
                branch_id=branch_id,
                alert_type="LOW_STOCK",
                medicine_id=medicine_id,
                batch_id=batch_id,
                message="Batch stock at or below configured reorder threshold",
            )
        if (
            0 <= (expiry_date - today).days <= near_days
            and (
                "NEAR_EXPIRY",
                str(batch_id),
            )
            not in seen
        ):
            self._repo.insert_alert(
                hospital_id=hospital_id,
                branch_id=branch_id,
                alert_type="NEAR_EXPIRY",
                medicine_id=medicine_id,
                batch_id=batch_id,
                message="Batch approaching expiry date",
            )

    def dispense(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
        prescription_id: UUID,
        items: list[DispenseItemInput],
        verified_by: UUID | None = None,
        allergy_override_reason: str | None = None,
        fefo_override_reason: str | None = None,
        controlled_second_signer_id: UUID | None = None,
    ) -> dict[str, object]:
        if not items:
            raise ValueError("at least one prescription item is required")
        rx = self._repo.get_prescription(
            prescription_id, hospital_id=hospital_id, branch_id=branch_id
        )
        if rx is None:
            raise NotFoundError("prescription not found")
        assert_dispensing_window(
            str(rx["status"]),
            cast(date, rx["valid_from"]),
            cast(date | None, rx["valid_until"]),
            today=date.today(),
        )
        patient_id = UUID(str(rx["patient_id"]))
        if self._repo.patient_is_deceased(patient_id, hospital_id=hospital_id):
            raise ValueError("cannot dispense for a deceased patient")
        verifier = verified_by or actor_id
        if verifier != actor_id:
            self._require_approver(verifier, "pharmacy:dispense_verify")
        allergens = self._repo.patient_allergens(patient_id, hospital_id=hospital_id)
        rx_items = {
            UUID(str(i["prescription_item_id"])): i
            for i in self._repo.list_prescription_items(prescription_id)
        }
        warnings: list[str] = []
        planned: list[tuple[dict[str, object], DispenseItemInput, Decimal, Decimal]] = []
        for item in items:
            if item.quantity <= 0:
                raise ValueError("dispensed quantity must be positive")
            rx_item = rx_items.get(item.prescription_item_id)
            if rx_item is None:
                raise ValueError("prescription item does not belong to this prescription")
            medicine_id = UUID(str(rx_item["medicine_id"]))
            medicine = self._repo.get_medicine(medicine_id, hospital_id=hospital_id)
            if medicine is None:
                raise NotFoundError("medicine not found")
            warnings.extend(allergy_warnings(allergens, str(medicine["active_ingredient"] or "")))
            authorized = Decimal(str(rx_item["prescribed_quantity"]))
            prior = self._repo.dispensed_quantity(item.prescription_item_id)
            state = partial_fill_state(authorized, prior + item.quantity)
            planned.append((rx_item, item, prior, state.remaining))
        if warnings and not (allergy_override_reason or "").strip():
            raise ValueError("allergy warning requires a non-blank override reason")
        if any(i.batch_id is not None for i in items) and not (fefo_override_reason or "").strip():
            raise ValueError("FEFO batch override requires a non-blank reason")

        # Row-lock every batch of every involved medicine before deduction.
        locked: dict[UUID, list[Any]] = {}
        for rx_item, _item, _, _ in planned:
            medicine_id = UUID(str(rx_item["medicine_id"]))
            if medicine_id not in locked:
                locked[medicine_id] = self._repo.lock_batches(
                    medicine_id=medicine_id, hospital_id=hospital_id, branch_id=branch_id
                )
        dispensing_id = uuid4()
        all_remaining: list[Decimal] = []
        for rx_item, item, _, remaining in planned:
            medicine_id = UUID(str(rx_item["medicine_id"]))
            batches = locked[medicine_id]
            if item.batch_id is not None:
                chosen = [b for b in batches if b.batch_id == item.batch_id]
                if not chosen:
                    raise ValueError("override batch is not available in this branch")
                allocations = fefo_allocations(chosen, item.quantity, today=date.today())
            else:
                allocations = fefo_allocations(batches, item.quantity, today=date.today())
            for allocation in allocations:
                self._repo.adjust_batch_stock(
                    allocation.batch_id,
                    hospital_id=hospital_id,
                    branch_id=branch_id,
                    direction="OUT",
                    quantity=allocation.quantity,
                    source_type="DISPENSING",
                    source_id=dispensing_id,
                    actor_id=actor_id,
                    idempotency_key=self._unique_key("dispensing", uuid4()),
                    reason="prescription dispensing (FEFO)",
                )
                self._repo.insert_dispensing_item(
                    dispensing_id=dispensing_id,
                    prescription_item_id=item.prescription_item_id,
                    medicine_id=medicine_id,
                    batch_id=allocation.batch_id,
                    quantity=allocation.quantity,
                    fefo_rank=allocation.fefo_rank,
                )
                medicine = self._repo.get_medicine(medicine_id, hospital_id=hospital_id)
                if medicine is not None and bool(medicine["controlled"]):
                    self._record_controlled_issue(
                        hospital_id=hospital_id,
                        branch_id=branch_id,
                        medicine_id=medicine_id,
                        batch_id=allocation.batch_id,
                        quantity=allocation.quantity,
                        source_id=dispensing_id,
                        patient_id=patient_id,
                        prescription_id=prescription_id,
                        actor_id=actor_id,
                        second_signer_id=controlled_second_signer_id,
                    )
                self._check_batch_alerts(
                    batch_id=allocation.batch_id,
                    medicine_id=medicine_id,
                    expiry_date=allocation.expiry_date,
                    balance=self._current_batch_qty(
                        allocation.batch_id, hospital_id=hospital_id, branch_id=branch_id
                    ),
                    hospital_id=hospital_id,
                    branch_id=branch_id,
                )
            all_remaining.append(remaining)
        status = "DISPENSED" if all(r == 0 for r in all_remaining) else "PARTIAL"
        self._repo.insert_dispensing(
            hospital_id=hospital_id,
            branch_id=branch_id,
            prescription_id=prescription_id,
            patient_id=patient_id,
            dispensed_by=actor_id,
            verified_by=verifier,
            status=status,
            allergy_override_reason=(allergy_override_reason or "").strip() or None,
            fefo_override_reason=(fefo_override_reason or "").strip() or None,
        )
        self._event(
            actor_id=actor_id,
            action="pharmacy:dispense",
            entity_type="dispensing",
            entity_id=dispensing_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            after={
                "prescription_id": str(prescription_id),
                "status": status,
                "verified_by": str(verifier),
            },
        )
        if (allergy_override_reason or "").strip():
            self._event(
                actor_id=actor_id,
                action="pharmacy:allergy_override",
                entity_type="dispensing",
                entity_id=dispensing_id,
                hospital_id=hospital_id,
                branch_id=branch_id,
                reason=allergy_override_reason,
            )
        if (fefo_override_reason or "").strip():
            self._event(
                actor_id=actor_id,
                action="pharmacy:fefo_override",
                entity_type="dispensing",
                entity_id=dispensing_id,
                hospital_id=hospital_id,
                branch_id=branch_id,
                reason=fefo_override_reason,
            )
        return {
            "dispensing_id": dispensing_id,
            "prescription_id": prescription_id,
            "patient_id": patient_id,
            "status": status,
            "verified_by": verifier,
            "allergy_warnings": warnings,
            "remaining_quantities": all_remaining,
        }

    def _current_batch_qty(self, batch_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> Decimal:
        batch = self._repo.get_batch(batch_id, hospital_id=hospital_id, branch_id=branch_id)
        if batch is None:
            raise NotFoundError("medicine batch not found")
        return Decimal(str(batch["quantity_on_hand"]))

    def _record_controlled_issue(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        medicine_id: UUID,
        batch_id: UUID,
        quantity: Decimal,
        source_id: UUID,
        patient_id: UUID,
        prescription_id: UUID,
        actor_id: UUID,
        second_signer_id: UUID | None,
    ) -> None:
        if second_signer_id is None or second_signer_id == actor_id:
            raise ValueError("controlled medicine issue requires a distinct second signer")
        self._require_approver(second_signer_id, "pharmacy:controlled_approve")
        if self._repo.user_full_name(second_signer_id) is None:
            raise ValueError("second signer must be a named user")
        previous = self._repo.last_controlled_balance(
            hospital_id=hospital_id, branch_id=branch_id, medicine_id=medicine_id
        )
        balance = controlled_running_balance(previous, Decimal("0"), quantity)
        self._repo.insert_controlled_entry(
            hospital_id=hospital_id,
            branch_id=branch_id,
            medicine_id=medicine_id,
            batch_id=batch_id,
            movement_type="ISSUE",
            quantity_in=Decimal("0"),
            quantity_out=quantity,
            running_balance=balance,
            source_type="DISPENSING",
            source_id=source_id,
            patient_id=patient_id,
            prescription_id=prescription_id,
            signer_one_id=actor_id,
            signer_two_id=second_signer_id,
            discrepancy=False,
            discrepancy_note=None,
        )

    def create_sale(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
        items: list[SaleItemInput],
        idempotency_key: str,
        patient_id: UUID | None = None,
        prescription_id: UUID | None = None,
        payment_method: str = "CASH",
    ) -> dict[str, object]:
        if not items or not idempotency_key.strip():
            raise ValueError("items and Idempotency-Key are required")
        existing = self._repo.get_sale_by_idempotency_key(idempotency_key.strip())
        if existing is not None:
            if (
                UUID(str(existing["hospital_id"])) != hospital_id
                or UUID(str(existing["branch_id"])) != branch_id
            ):
                raise ConflictError("idempotency key belongs to another branch")
            return {"sale_id": existing["sale_id"], "replayed": True}
        if patient_id is not None and self._repo.patient_is_deceased(
            patient_id, hospital_id=hospital_id
        ):
            raise ValueError("cannot sell to a deceased patient")
        rx_items: set[UUID] = set()
        if prescription_id is not None:
            rx = self._repo.get_prescription(
                prescription_id, hospital_id=hospital_id, branch_id=branch_id
            )
            if rx is None:
                raise NotFoundError("prescription not found")
            assert_dispensing_window(
                str(rx["status"]),
                cast(date, rx["valid_from"]),
                cast(date | None, rx["valid_until"]),
                today=date.today(),
            )
            if patient_id is None:
                patient_id = UUID(str(rx["patient_id"]))
            rx_items = {
                UUID(str(i["medicine_id"]))
                for i in self._repo.list_prescription_items(prescription_id)
            }
        for item in items:
            if item.quantity <= 0 or item.unit_price < 0:
                raise ValueError("sale quantity must be positive and unit price non-negative")
            medicine = self._repo.get_medicine(item.medicine_id, hospital_id=hospital_id)
            if medicine is None:
                raise NotFoundError("medicine not found")
            if bool(medicine["prescription_only"]) and (
                prescription_id is None or item.medicine_id not in rx_items
            ):
                raise ValueError("prescription-only medicine requires a valid linked prescription")
        locked: dict[UUID, list[Any]] = {}
        for item in items:
            if item.medicine_id not in locked:
                locked[item.medicine_id] = self._repo.lock_batches(
                    medicine_id=item.medicine_id, hospital_id=hospital_id, branch_id=branch_id
                )
        allotments: list[tuple[SaleItemInput, list[FefoAllocation]]] = []
        for item in items:
            allocations = fefo_allocations(
                locked[item.medicine_id], item.quantity, today=date.today()
            )
            allotments.append((item, allocations))
        total = sum((item.quantity * item.unit_price for item, _ in allotments), Decimal("0"))
        sale_id = uuid4()
        sale_no = f"PH-S-{sale_id.hex[:10].upper()}"
        self._repo.insert_sale(
            hospital_id=hospital_id,
            branch_id=branch_id,
            sale_no=sale_no,
            patient_id=patient_id,
            prescription_id=prescription_id,
            interim_amount=total,
            payment_method=payment_method.strip().upper(),
            idempotency_key=idempotency_key.strip(),
            actor_id=actor_id,
        )
        for item, allocations in allotments:
            for allocation in allocations:
                self._repo.adjust_batch_stock(
                    allocation.batch_id,
                    hospital_id=hospital_id,
                    branch_id=branch_id,
                    direction="OUT",
                    quantity=allocation.quantity,
                    source_type="PHARMACY_SALE",
                    source_id=sale_id,
                    actor_id=actor_id,
                    idempotency_key=self._unique_key("sale", uuid4()),
                    reason="pharmacy POS sale (ADR-007 interim receipt)",
                )
                self._repo.insert_sale_item(
                    sale_id=sale_id,
                    medicine_id=item.medicine_id,
                    batch_id=allocation.batch_id,
                    quantity=allocation.quantity,
                    unit_price=item.unit_price,
                    fefo_rank=allocation.fefo_rank,
                )
                self._check_batch_alerts(
                    batch_id=allocation.batch_id,
                    medicine_id=item.medicine_id,
                    expiry_date=allocation.expiry_date,
                    balance=self._current_batch_qty(
                        allocation.batch_id, hospital_id=hospital_id, branch_id=branch_id
                    ),
                    hospital_id=hospital_id,
                    branch_id=branch_id,
                )
        self._event(
            actor_id=actor_id,
            action="pharmacy:sale",
            entity_type="pharmacy_sale",
            entity_id=sale_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            after={
                "sale_no": sale_no,
                "interim_payment": True,
                "interim_amount": str(total),
                "billing_rows_written": False,
                "correlation_id": get_correlation_id(),
            },
        )
        return {"sale_id": sale_id, "sale_no": sale_no, "interim_amount": total, "replayed": False}

    def record_return(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
        sale_id: UUID,
        sale_item_id: UUID,
        quantity: Decimal,
        reason: str,
    ) -> dict[str, object]:
        reason = reason.strip()
        if quantity <= 0 or not reason:
            raise ValueError("quantity must be positive and reason is required")
        sale = self._repo.get_sale(sale_id, hospital_id=hospital_id, branch_id=branch_id)
        if sale is None:
            raise NotFoundError("sale not found")
        items = [
            i
            for i in self._repo.get_sale_items(sale_id)
            if UUID(str(i["sale_item_id"])) == sale_item_id
        ]
        if not items:
            raise NotFoundError("sale item not found")
        sale_item = items[0]
        returned = sum(
            (
                Decimal(str(r["quantity"]))
                for r in self._repo.list_returns(hospital_id=hospital_id, branch_id=branch_id)
                if UUID(str(r["sale_item_id"])) == sale_item_id
            ),
            Decimal("0"),
        )
        if returned + quantity > Decimal(str(sale_item["quantity"])):
            raise ValueError("return quantity exceeds sold quantity")
        quarantine_no = f"RET-{sale_item_id.hex[:12]}"
        quarantine_batch_id = self._repo.insert_batch(
            hospital_id=hospital_id,
            branch_id=branch_id,
            medicine_id=UUID(str(sale_item["medicine_id"])),
            batch_no=quarantine_no,
            expiry_date=cast(date, sale_item["expiry_date"]),
            unit_cost=Decimal(str(sale_item["unit_price"])),
            status="QUARANTINED",
            actor_id=actor_id,
            quarantine_reason=reason,
        )
        adjustment = self._repo.adjust_batch_stock(
            quarantine_batch_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            direction="IN",
            quantity=quantity,
            source_type="SALES_RETURN",
            source_id=sale_id,
            actor_id=actor_id,
            idempotency_key=self._unique_key("return_in", quarantine_batch_id),
            reason=reason,
        )
        return_id = self._repo.insert_return(
            hospital_id=hospital_id,
            branch_id=branch_id,
            sale_id=sale_id,
            sale_item_id=sale_item_id,
            quantity=quantity,
            quarantine_batch_id=quarantine_batch_id,
            reason=reason,
            actor_id=actor_id,
            stock_transaction_id=adjustment.transaction_id,
        )
        self._event(
            actor_id=actor_id,
            action="pharmacy:return_quarantine",
            entity_type="sales_return",
            entity_id=return_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            after={
                "quarantine_batch_id": str(quarantine_batch_id),
                "balance": str(adjustment.balance),
            },
            reason=reason,
        )
        return {
            "return_id": return_id,
            "quarantine_batch_id": quarantine_batch_id,
            "resolution": "PENDING",
        }

    def resolve_return(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
        return_id: UUID,
        resolution: str,
        reason: str,
    ) -> dict[str, object]:
        if resolution not in ("RESTOCKED", "WRITTEN_OFF") or not reason.strip():
            raise ValueError("resolution must be RESTOCKED or WRITTEN_OFF with a reason")
        record = self._repo.get_return(return_id, hospital_id=hospital_id, branch_id=branch_id)
        if record is None:
            raise NotFoundError("sales return not found")
        if str(record["resolution"]) != "PENDING":
            raise ConflictError("sales return already resolved")
        quarantine_batch_id = UUID(str(record["quarantine_batch_id"]))
        quantity = Decimal(str(record["quantity"]))
        out_adjustment = self._repo.adjust_batch_stock(
            quarantine_batch_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            direction="OUT",
            quantity=quantity,
            source_type="RETURN_RESTOCK" if resolution == "RESTOCKED" else "RETURN_WRITE_OFF",
            source_id=return_id,
            actor_id=actor_id,
            idempotency_key=self._unique_key("return_out", return_id),
            reason=reason.strip(),
        )
        if resolution == "RESTOCKED":
            sale_items = self._repo.get_sale_items(UUID(str(record["sale_id"])))
            match = [
                i
                for i in sale_items
                if UUID(str(i["sale_item_id"])) == UUID(str(record["sale_item_id"]))
            ]
            if not match:
                raise NotFoundError("sale item not found")
            medicine_id = UUID(str(match[0]["medicine_id"]))
            candidates = [
                b
                for b in self._repo.lock_batches(
                    medicine_id=medicine_id, hospital_id=hospital_id, branch_id=branch_id
                )
                if b.status == "AVAILABLE" and b.expiry_date >= date.today()
            ]
            if not candidates:
                raise ValueError("no available batch for restock")
            candidates.sort(key=lambda b: (b.expiry_date, str(b.batch_id)))
            self._repo.adjust_batch_stock(
                candidates[0].batch_id,
                hospital_id=hospital_id,
                branch_id=branch_id,
                direction="IN",
                quantity=quantity,
                source_type="RETURN_RESTOCK",
                source_id=return_id,
                actor_id=actor_id,
                idempotency_key=self._unique_key("return_restock", return_id),
                reason=reason.strip(),
            )
        self._repo.resolve_return(
            return_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            resolution=resolution,
            resolved_by=actor_id,
            reason=reason.strip(),
            stock_transaction_id=out_adjustment.transaction_id,
        )
        self._event(
            actor_id=actor_id,
            action="pharmacy:return_resolve",
            entity_type="sales_return",
            entity_id=return_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            after={"resolution": resolution},
            reason=reason,
        )
        return {"return_id": return_id, "resolution": resolution}

    def correct_stock(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
        stock_transaction_id: UUID,
        quantity: Decimal,
        reason: str,
        approver_id: UUID,
    ) -> dict[str, object]:
        if quantity <= 0 or not reason.strip():
            raise ValueError("quantity must be positive and reason is required")
        if approver_id == actor_id:
            raise ConflictError("correction creator and approver must be different users")
        self._require_approver(approver_id, "pharmacy:stock_approve")
        original = self._repo.get_stock_transaction(
            stock_transaction_id, hospital_id=hospital_id, branch_id=branch_id
        )
        if original is None:
            raise NotFoundError("stock transaction not found")
        correction_direction = "OUT" if Decimal(str(original["quantity_in"])) > 0 else "IN"
        adjustment = self._repo.adjust_batch_stock(
            UUID(str(original["medicine_batch_id"])),
            hospital_id=hospital_id,
            branch_id=branch_id,
            direction=correction_direction,
            quantity=quantity,
            source_type="STOCK_CORRECTION",
            source_id=stock_transaction_id,
            actor_id=actor_id,
            idempotency_key=self._unique_key("correction", uuid4()),
            reason=reason.strip(),
            approved_by=approver_id,
            linked_transaction_id=stock_transaction_id,
        )
        balance = adjustment.balance
        self._event(
            actor_id=actor_id,
            action="pharmacy:stock_correction",
            entity_type="stock_transaction",
            entity_id=stock_transaction_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            after={
                "direction": correction_direction,
                "quantity": str(quantity),
                "approver_id": str(approver_id),
                "balance": str(balance),
            },
            reason=reason,
        )
        return {
            "corrected_transaction_id": stock_transaction_id,
            "direction": correction_direction,
            "quantity": quantity,
            "balance": balance,
        }

    def record_controlled_entry(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        actor_id: UUID,
        medicine_id: UUID,
        movement_type: str,
        quantity_in: Decimal,
        quantity_out: Decimal,
        source_type: str,
        source_id: UUID,
        patient_id: UUID | None,
        prescription_id: UUID | None,
        signer_one_id: UUID,
        signer_two_id: UUID,
        discrepancy_note: str | None = None,
    ) -> dict[str, object]:
        medicine = self._repo.get_medicine(medicine_id, hospital_id=hospital_id)
        if medicine is None:
            raise NotFoundError("medicine not found")
        if not bool(medicine["controlled"]):
            raise ValueError("medicine is not controlled")
        if movement_type not in ("RECEIPT", "ISSUE", "ADJUSTMENT"):
            raise ValueError("invalid controlled movement type")
        if signer_one_id == signer_two_id:
            raise ValueError("two distinct named signers are required")
        self._require_approver(signer_two_id, "pharmacy:controlled_approve")
        if not self._repo.user_full_name(signer_one_id) or not self._repo.user_full_name(
            signer_two_id
        ):
            raise ValueError("both signers must be named users")
        previous = self._repo.last_controlled_balance(
            hospital_id=hospital_id, branch_id=branch_id, medicine_id=medicine_id
        )
        running = controlled_running_balance(previous, quantity_in, quantity_out)
        expected_ledger = sum(
            (
                Decimal(str(t["quantity_in"])) - Decimal(str(t["quantity_out"]))
                for t in self._repo.list_stock_transactions(
                    hospital_id=hospital_id, branch_id=branch_id, limit=500
                )
            ),
            Decimal("0"),
        )
        discrepancy = bool((discrepancy_note or "").strip()) or running != expected_ledger
        note = (discrepancy_note or "").strip() or (
            "register running balance differs from medicine stock ledger"
            if running != expected_ledger
            else None
        )
        entry_id = self._repo.insert_controlled_entry(
            hospital_id=hospital_id,
            branch_id=branch_id,
            medicine_id=medicine_id,
            batch_id=None,
            movement_type=movement_type,
            quantity_in=quantity_in,
            quantity_out=quantity_out,
            running_balance=running,
            source_type=source_type,
            source_id=source_id,
            patient_id=patient_id,
            prescription_id=prescription_id,
            signer_one_id=signer_one_id,
            signer_two_id=signer_two_id,
            discrepancy=discrepancy,
            discrepancy_note=note,
        )
        if discrepancy:
            self._repo.insert_alert(
                hospital_id=hospital_id,
                branch_id=branch_id,
                alert_type="CONTROLLED_DISCREPANCY",
                medicine_id=medicine_id,
                batch_id=None,
                message="Controlled-drug register discrepancy detected",
            )
            self._event(
                actor_id=actor_id,
                action="pharmacy:controlled_discrepancy",
                entity_type="controlled_drug_register",
                entity_id=entry_id,
                hospital_id=hospital_id,
                branch_id=branch_id,
                reason=note,
            )
        self._event(
            actor_id=actor_id,
            action="pharmacy:controlled_entry",
            entity_type="controlled_drug_register",
            entity_id=entry_id,
            hospital_id=hospital_id,
            branch_id=branch_id,
            after={
                "signer_one_id": str(signer_one_id),
                "signer_two_id": str(signer_two_id),
                "running_balance": str(running),
                "discrepancy": discrepancy,
            },
        )
        return {
            "register_id": entry_id,
            "running_balance": running,
            "discrepancy": discrepancy,
            "discrepancy_note": note,
        }
