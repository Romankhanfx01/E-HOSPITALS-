from __future__ import annotations

from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import get_audit_writer, get_db
from ehospital.modules.organization.contracts import build_service_catalogue
from ehospital.shared.audit import AuditWriter

from ..application.service import OrderComposerService
from ..domain.order import Order
from ..infrastructure.defaults import DefaultPaymentGate, SettingsFeatureFlags
from ..infrastructure.repository import PgOrderRepository


# Test repositories belong in tests; production always uses PostgreSQL.
class MemoryOrderRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, Order] = {}

    def add(self, order: Order) -> None:
        self.items[order.id] = order

    def get(self, order_id: UUID, hospital_id: UUID) -> Order | None:
        order = self.items.get(order_id)
        return order if order and order.hospital_id == hospital_id else None


def get_order_service(
    request: Request,
    session: Session = Depends(get_db),
    audit: AuditWriter = Depends(get_audit_writer),
) -> OrderComposerService:
    # Production persistence is request-scoped; no process-memory fallback may hide lost orders.
    flags = getattr(request.app.state, "order_feature_flags", None)
    if flags is None:
        settings = getattr(request.app.state, "settings", None)
        flags = SettingsFeatureFlags(
            {
                "orders.lab": bool(getattr(settings, "order_lab_enabled", True)),
                "orders.radiology": bool(getattr(settings, "order_radiology_enabled", True)),
            }
        )
    return OrderComposerService(
        PgOrderRepository(session),
        flags,
        DefaultPaymentGate(),
        audit,
        build_service_catalogue(session),
    )
