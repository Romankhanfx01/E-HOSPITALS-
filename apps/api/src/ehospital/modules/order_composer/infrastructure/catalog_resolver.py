"""Resolve order lines through the Organization public catalogue contract."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from ehospital.modules.organization.contracts import ServiceCataloguePort

from ..domain.order import OrderLine


class CatalogOrderLineResolver:
    def __init__(self, catalogue: ServiceCataloguePort, *, payer_code: str = "SELF") -> None:
        self.catalogue = catalogue
        self.payer_code = payer_code

    def resolve(
        self,
        lines: tuple[OrderLine, ...],
        *,
        hospital_id: UUID,
        branch_id: UUID,
        on_date: date,
    ) -> tuple[OrderLine, ...]:
        resolved: list[OrderLine] = []
        for line in lines:
            code, name, amount_minor = self.catalogue.resolve_order_line(
                service_id=line.service_id,
                hospital_id=hospital_id,
                branch_id=branch_id,
                payer_code=self.payer_code,
                on_date=on_date,
            )
            resolved.append(
                OrderLine(
                    service_id=line.service_id,
                    code=code,
                    name=name,
                    quantity=line.quantity,
                    unit_price_minor=amount_minor,
                    metadata=line.metadata,
                )
            )
        return tuple(resolved)
