"""PostgreSQL service catalogue and effective-dated price repositories."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.organization.domain.ports import (
    ServicePriceRepository,
    ServiceRepository,
)
from ehospital.modules.organization.domain.service import Service, ServicePrice, ServiceStatus

_SERVICE_COLUMNS = (
    "service_id, hospital_id, code, name, category, department_id, description, "
    "tax_applicable, status, created_at, updated_at"
)
_PRICE_COLUMNS = (
    "service_price_id, service_id, branch_id, payer_code, amount, effective_from, "
    "effective_to, change_reason, created_by, created_at"
)


class PgServiceRepository(ServiceRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Service:
        m = row._mapping
        return Service(
            id=UUID(str(m["service_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            code=str(m["code"]),
            name=str(m["name"]),
            category=str(m["category"]),
            department_id=UUID(str(m["department_id"])) if m["department_id"] else None,
            description=m["description"],
            tax_applicable=bool(m["tax_applicable"]),
            status=ServiceStatus(str(m["status"])),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
        )

    @staticmethod
    def _params(service: Service) -> dict[str, object]:
        return {
            "id": service.id,
            "hospital_id": service.hospital_id,
            "code": service.code,
            "name": service.name,
            "category": service.category,
            "department_id": service.department_id,
            "description": service.description,
            "tax_applicable": service.tax_applicable,
            "status": service.status.value,
            "created_at": service.created_at,
            "updated_at": service.updated_at,
        }

    def add(self, service: Service) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.service_catalog
                   (service_id, hospital_id, code, name, category, department_id,
                    description, tax_applicable, status, created_at, updated_at)
                   VALUES (:id, :hospital_id, :code, :name, :category, :department_id,
                           :description, :tax_applicable, :status, :created_at, :updated_at)"""
            ),
            self._params(service),
        )

    def get(self, service_id: UUID) -> Service | None:
        row = self._session.execute(
            text(
                f"SELECT {_SERVICE_COLUMNS} FROM ehospital.service_catalog WHERE service_id = :id"  # nosec B608 - static column list; bound params
            ),
            {"id": service_id},
        ).first()
        return self._to_domain(row) if row else None

    def get_by_code(self, hospital_id: UUID, code: str) -> Service | None:
        row = self._session.execute(
            text(
                f"SELECT {_SERVICE_COLUMNS} FROM ehospital.service_catalog "  # nosec B608 - static column list; bound params
                "WHERE hospital_id = :hospital_id AND code = :code"
            ),
            {"hospital_id": hospital_id, "code": code},
        ).first()
        return self._to_domain(row) if row else None

    def list_by_hospital(
        self, hospital_id: UUID, *, category: str | None = None, status: str | None = None
    ) -> Sequence[Service]:
        rows = self._session.execute(
            text(
                f"""SELECT {_SERVICE_COLUMNS} FROM ehospital.service_catalog
                    WHERE hospital_id = :hospital_id
                      AND (CAST(:category AS text) IS NULL OR category = :category)
                      AND (CAST(:status AS text) IS NULL OR status = :status)
                    ORDER BY code"""  # nosec B608 - static column list; bound params
            ),
            {
                "hospital_id": hospital_id,
                "category": category.strip().upper() if category else None,
                "status": status.strip().upper() if status else None,
            },
        ).all()
        return [self._to_domain(row) for row in rows]

    def save(self, service: Service) -> None:
        self._session.execute(
            text(
                """UPDATE ehospital.service_catalog SET
                     name = :name, category = :category, department_id = :department_id,
                     description = :description, tax_applicable = :tax_applicable,
                     status = :status, updated_at = :updated_at
                   WHERE service_id = :id AND hospital_id = :hospital_id"""
            ),
            self._params(service),
        )

    def delete(self, service_id: UUID) -> None:
        self._session.execute(
            text("DELETE FROM ehospital.service_catalog WHERE service_id = :id"),
            {"id": service_id},
        )

    def is_in_use(self, service_id: UUID) -> bool:
        return bool(
            self._session.execute(
                text(
                    """SELECT EXISTS (
                         SELECT 1 FROM ehospital.service_prices WHERE service_id = :id
                         UNION ALL
                         SELECT 1 FROM ehospital.invoice_items WHERE service_id = :id
                       )"""
                ),
                {"id": service_id},
            ).scalar_one()
        )


class PgServiceCataloguePort:
    """Public adapter used by other modules through organization.contracts."""

    def __init__(self, session: Session) -> None:
        self._services = PgServiceRepository(session)
        self._prices = PgServicePriceRepository(session)

    def resolve_order_line(
        self,
        *,
        service_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        payer_code: str,
        on_date: date,
    ) -> tuple[str, str, int]:
        service = self._services.get(service_id)
        if (
            service is None
            or service.hospital_id != hospital_id
            or service.status != ServiceStatus.ACTIVE
        ):
            raise ValueError("service is not active in the current hospital")
        price = self._prices.resolve(service_id, branch_id, payer_code, on_date)
        if price is None:
            raise ValueError("no effective price exists for the service and branch")
        return service.code, service.name, int(price.amount * 100)


class PgServicePriceRepository(ServicePriceRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> ServicePrice:
        m = row._mapping
        return ServicePrice(
            id=UUID(str(m["service_price_id"])),
            service_id=UUID(str(m["service_id"])),
            branch_id=UUID(str(m["branch_id"])),
            payer_code=str(m["payer_code"]),
            amount=Decimal(str(m["amount"])),
            effective_from=m["effective_from"],
            effective_to=m["effective_to"],
            change_reason=m["change_reason"],
            created_by=UUID(str(m["created_by"])) if m["created_by"] else None,
            created_at=m["created_at"],
        )

    def get(self, price_id: UUID) -> ServicePrice | None:
        row = self._session.execute(
            text(
                f"SELECT {_PRICE_COLUMNS} FROM ehospital.service_prices "  # nosec B608 - static column list; bound params
                "WHERE service_price_id = :id"
            ),
            {"id": price_id},
        ).first()
        return self._to_domain(row) if row else None

    def get_current(
        self, service_id: UUID, branch_id: UUID, payer_code: str
    ) -> ServicePrice | None:
        row = self._session.execute(
            text(
                f"""SELECT {_PRICE_COLUMNS} FROM ehospital.service_prices
                    WHERE service_id = :service_id AND branch_id = :branch_id
                      AND payer_code = :payer_code AND effective_to IS NULL
                    ORDER BY effective_from DESC LIMIT 1"""  # nosec B608 - static column list; bound params
            ),
            {
                "service_id": service_id,
                "branch_id": branch_id,
                "payer_code": payer_code.strip().upper(),
            },
        ).first()
        return self._to_domain(row) if row else None

    def list_history(
        self,
        service_id: UUID,
        *,
        branch_id: UUID | None = None,
        payer_code: str | None = None,
    ) -> Sequence[ServicePrice]:
        rows = self._session.execute(
            text(
                f"""SELECT {_PRICE_COLUMNS} FROM ehospital.service_prices
                    WHERE service_id = :service_id
                      AND (CAST(:branch_id AS uuid) IS NULL
                           OR branch_id = CAST(:branch_id AS uuid))
                      AND (CAST(:payer_code AS text) IS NULL OR payer_code = :payer_code)
                    ORDER BY effective_from DESC, created_at DESC"""  # nosec B608 - static column list; bound params
            ),
            {
                "service_id": service_id,
                "branch_id": str(branch_id) if branch_id else None,
                "payer_code": payer_code.strip().upper() if payer_code else None,
            },
        ).all()
        return [self._to_domain(row) for row in rows]

    def add_replacing_current(
        self, new_price: ServicePrice, *, current_price_id: UUID | None
    ) -> None:
        if current_price_id is not None:
            self._session.execute(
                text(
                    """UPDATE ehospital.service_prices SET effective_to = :effective_from
                       WHERE service_price_id = :id AND effective_to IS NULL"""
                ),
                {"id": current_price_id, "effective_from": new_price.effective_from},
            )
        self._session.execute(
            text(
                """INSERT INTO ehospital.service_prices
                   (service_price_id, service_id, branch_id, payer_code, amount,
                    effective_from, effective_to, change_reason, created_by, created_at)
                   VALUES (:id, :service_id, :branch_id, :payer_code, :amount,
                           :effective_from, :effective_to, :change_reason, :created_by,
                           :created_at)"""
            ),
            {
                "id": new_price.id,
                "service_id": new_price.service_id,
                "branch_id": new_price.branch_id,
                "payer_code": new_price.payer_code,
                "amount": new_price.amount,
                "effective_from": new_price.effective_from,
                "effective_to": new_price.effective_to,
                "change_reason": new_price.change_reason,
                "created_by": new_price.created_by,
                "created_at": new_price.created_at,
            },
        )

    def resolve(
        self, service_id: UUID, branch_id: UUID, payer_code: str, on_date: date
    ) -> ServicePrice | None:
        row = self._session.execute(
            text(
                f"""SELECT {_PRICE_COLUMNS} FROM ehospital.service_prices
                    WHERE service_id = :service_id AND branch_id = :branch_id
                      AND payer_code = :payer_code
                      AND effective_from <= :on_date
                      AND (effective_to IS NULL OR effective_to > :on_date)
                    ORDER BY effective_from DESC LIMIT 1"""  # nosec B608 - static column list; bound params
            ),
            {
                "service_id": service_id,
                "branch_id": branch_id,
                "payer_code": payer_code,
                "on_date": on_date,
            },
        ).first()
        return self._to_domain(row) if row else None
