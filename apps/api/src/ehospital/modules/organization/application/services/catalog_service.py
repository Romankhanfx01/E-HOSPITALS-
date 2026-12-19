"""Service catalogue with effective-dated prices (ADM-002, ADM-004)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.commands import (
    AddServicePriceCommand,
    CreateServiceCommand,
    UpdateServiceCommand,
)
from ehospital.modules.organization.application.errors import ConflictError, NotFoundError
from ehospital.modules.organization.application.services.base import AuditedService
from ehospital.modules.organization.domain.ports import (
    BranchRepository,
    DepartmentRepository,
    ServicePriceRepository,
    ServiceRepository,
)
from ehospital.modules.organization.domain.service import Service, ServicePrice
from ehospital.shared.audit import AuditWriter


class ServiceCatalogService(AuditedService):
    def __init__(
        self,
        *,
        service_repo: ServiceRepository,
        price_repo: ServicePriceRepository,
        branch_repo: BranchRepository,
        department_repo: DepartmentRepository,
        audit_writer: AuditWriter | None = None,
    ) -> None:
        super().__init__(audit_writer)
        self._services = service_repo
        self._prices = price_repo
        self._branches = branch_repo
        self._departments = department_repo

    def list_services(
        self,
        actor: ActingUser,
        *,
        category: str | None = None,
        status: str | None = None,
    ) -> Sequence[Service]:
        self.require(actor, "organization:read")
        return self._services.list_by_hospital(actor.hospital_id, category=category, status=status)

    def _owned_service(self, service_id: UUID, actor: ActingUser) -> Service:
        service = self._services.get(service_id)
        if service is None or service.hospital_id != actor.hospital_id:
            raise NotFoundError("Service not found")
        return service

    def _check_department(self, department_id: UUID | None, actor: ActingUser) -> None:
        if department_id is None:
            return
        department = self._departments.get(department_id)
        if department is None or department.hospital_id != actor.hospital_id:
            raise NotFoundError("Department not found")

    def create_service(self, cmd: CreateServiceCommand, actor: ActingUser) -> Service:
        self.require(actor, "organization:manage")
        self._check_department(cmd.department_id, actor)
        service = Service.create(
            hospital_id=actor.hospital_id,
            code=cmd.code,
            name=cmd.name,
            category=cmd.category,
            department_id=cmd.department_id,
            description=cmd.description,
            tax_applicable=cmd.tax_applicable,
        )
        if self._services.get_by_code(actor.hospital_id, service.code) is not None:
            raise ConflictError(f"Service code '{service.code}' already exists")
        self._services.add(service)
        self.audit(
            actor,
            "service:create",
            "service_catalog",
            service.id,
            after=self._service_dict(service),
        )
        return service

    def update_service(self, cmd: UpdateServiceCommand, actor: ActingUser) -> Service:
        self.require(actor, "organization:manage")
        service = self._owned_service(cmd.service_id, actor)
        self._check_department(cmd.department_id, actor)
        before = self._service_dict(service)
        service.update(
            name=cmd.name,
            category=cmd.category,
            department_id=cmd.department_id,
            description=cmd.description,
            tax_applicable=cmd.tax_applicable,
        )
        self._services.save(service)
        self.audit(
            actor,
            "service:update",
            "service_catalog",
            service.id,
            before=before,
            after=self._service_dict(service),
        )
        return service

    def deactivate_service(self, service_id: UUID, actor: ActingUser) -> Service:
        self.require(actor, "organization:manage")
        service = self._owned_service(service_id, actor)
        if service.status.value == "INACTIVE":
            return service
        before = self._service_dict(service)
        service.deactivate()
        self._services.save(service)
        self.audit(
            actor,
            "service:deactivate",
            "service_catalog",
            service.id,
            before=before,
            after=self._service_dict(service),
        )
        return service

    def delete_service(self, service_id: UUID, actor: ActingUser) -> None:
        """ADM-004: a service that has prices or billed lines is never deleted."""
        self.require(actor, "organization:manage")
        service = self._owned_service(service_id, actor)
        if self._services.is_in_use(service.id):
            raise ConflictError("Service is in use; deactivate it instead")
        before = self._service_dict(service)
        self._services.delete(service.id)
        self.audit(actor, "service:delete", "service_catalog", service.id, before=before)

    def list_prices(
        self,
        service_id: UUID,
        actor: ActingUser,
        *,
        branch_id: UUID | None = None,
        payer_code: str | None = None,
    ) -> Sequence[ServicePrice]:
        self.require(actor, "organization:read")
        self._owned_service(service_id, actor)
        return self._prices.list_history(service_id, branch_id=branch_id, payer_code=payer_code)

    def add_price(self, cmd: AddServicePriceCommand, actor: ActingUser) -> ServicePrice:
        """Close the current row at the new effective date and append the new tariff.

        Existing invoice lines snapshot their unit price, so past documents are never
        rewritten by a later price.
        """
        self.require(actor, "organization:manage")
        self._owned_service(cmd.service_id, actor)
        branch = self._branches.get(cmd.branch_id)
        if branch is None or branch.hospital_id != actor.hospital_id:
            raise NotFoundError("Branch not found")
        price = ServicePrice.create(
            service_id=cmd.service_id,
            branch_id=cmd.branch_id,
            payer_code=cmd.payer_code,
            amount=cmd.amount,
            effective_from=cmd.effective_from,
            reason=cmd.reason,
            created_by=actor.user_id,
        )
        current = self._prices.get_current(price.service_id, price.branch_id, price.payer_code)
        if current is not None and price.effective_from <= current.effective_from:
            raise ConflictError("New price must take effect after the current price effective date")
        self._prices.add_replacing_current(
            price, current_price_id=current.id if current is not None else None
        )
        self.audit(
            actor,
            "service_price:add",
            "service_prices",
            price.id,
            before=self._price_dict(current) if current is not None else None,
            after=self._price_dict(price),
            reason=price.change_reason,
        )
        return price

    def resolve_price(
        self,
        service_id: UUID,
        actor: ActingUser,
        *,
        branch_id: UUID,
        payer_code: str,
        on_date: date | None,
    ) -> ServicePrice | None:
        self.require(actor, "organization:read")
        self._owned_service(service_id, actor)
        branch = self._branches.get(branch_id)
        if branch is None or branch.hospital_id != actor.hospital_id:
            raise NotFoundError("Branch not found")
        return self._prices.resolve(
            service_id, branch_id, payer_code.strip().upper(), on_date or datetime.now(UTC).date()
        )

    @staticmethod
    def _service_dict(service: Service) -> dict[str, object]:
        return {
            "code": service.code,
            "name": service.name,
            "category": service.category,
            "department_id": str(service.department_id) if service.department_id else None,
            "description": service.description,
            "tax_applicable": service.tax_applicable,
            "status": service.status.value,
        }

    @staticmethod
    def _price_dict(price: ServicePrice) -> dict[str, object]:
        return {
            "service_id": str(price.service_id),
            "branch_id": str(price.branch_id),
            "payer_code": price.payer_code,
            "amount": str(price.amount),
            "effective_from": price.effective_from.isoformat(),
            "effective_to": price.effective_to.isoformat() if price.effective_to else None,
            "change_reason": price.change_reason,
        }
