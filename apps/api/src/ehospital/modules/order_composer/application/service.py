from __future__ import annotations

from dataclasses import dataclass, replace

from ehospital.modules.organization.contracts import ServiceCataloguePort
from ehospital.shared.audit import AuditEvent, AuditWriter

from ..domain.order import Order
from ..domain.ports import FeatureFlags, OrderRepository, PaymentGate, ScopedRecords
from .commands import CreateOrderCommand


@dataclass(slots=True)
class OrderComposerService:
    orders: OrderRepository
    flags: FeatureFlags
    payments: PaymentGate
    audit: AuditWriter
    catalog: ServiceCataloguePort | None = None

    def create(self, command: CreateOrderCommand, *, correlation_id: str) -> Order:
        if isinstance(self.orders, ScopedRecords):
            if not self.orders.patient_owned(
                command.patient_id, command.hospital_id, command.branch_id
            ):
                raise ValueError("patient is not in the requested hospital branch")
            if command.encounter_id and not self.orders.encounter_owned(
                command.encounter_id, command.patient_id, command.hospital_id, command.branch_id
            ):
                raise ValueError("encounter is not owned by the patient and hospital branch")
        flag = "orders.lab" if command.kind.value == "LAB" else "orders.radiology"
        if not self.flags.enabled(
            flag, hospital_id=command.hospital_id, branch_id=command.branch_id
        ):
            raise ValueError(f"{command.kind.value.lower()} ordering is disabled")
        if self.catalog is not None:
            resolved = tuple(
                replace(
                    line,
                    code=code,
                    name=name,
                    unit_price_minor=amount_minor,
                )
                for line in command.lines
                for code, name, amount_minor in [
                    self.catalog.resolve_order_line(
                        service_id=line.service_id,
                        hospital_id=command.hospital_id,
                        branch_id=command.branch_id,
                        payer_code="SELF",
                        on_date=command.created_at.date(),
                    )
                ]
            )
            command = replace(command, lines=resolved)
        order = Order.create(**command.to_domain_kwargs())
        if order.total_minor and order.payment_status.value == "PENDING":
            self.payments.authorize(
                order_id=order.id, amount_minor=order.total_minor, currency="PKR"
            )
        self.orders.add(order)
        self.audit.append(
            AuditEvent(
                actor=str(command.created_by) if command.created_by else None,
                action="order:credit_override" if command.credit_authorized else "order:create",
                entity_type="order",
                entity_id=order.id,
                before=None,
                after={
                    "kind": order.kind.value,
                    "patient_id": str(order.patient_id),
                    "status": order.status.value,
                },
                reason=order.override_reason,
                correlation_id=correlation_id,
                hospital_id=order.hospital_id,
                branch_id=order.branch_id,
            )
        )
        return order
