"""Public contracts of the Organization module.

Consumers import only this module. Implementations and repositories remain private
and are assembled by the composition factories below.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Protocol
from uuid import UUID

from ehospital.modules.organization.application.commands import (
    AddServicePriceCommand,
    UpdateHospitalSettingsCommand,
)
from ehospital.modules.organization.application.errors import ConflictError, NotFoundError
from ehospital.modules.organization.application.services.catalog_service import (
    ServiceCatalogService,
)
from ehospital.modules.organization.domain.hospital import HospitalSettings
from ehospital.modules.organization.domain.service import ServicePrice


class ScheduleAvailabilityPort(Protocol):
    def validate(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID,
        doctor_id: UUID,
        schedule_id: UUID | None,
        scheduled_at: datetime,
        exclude_appointment_id: UUID | None = None,
    ) -> None: ...


class ServiceCataloguePort(Protocol):
    def resolve_order_line(
        self,
        *,
        service_id: UUID,
        hospital_id: UUID,
        branch_id: UUID,
        payer_code: str,
        on_date: date,
    ) -> tuple[str, str, int]: ...


def build_schedule_availability(session: Any, appointments: Any) -> ScheduleAvailabilityPort:
    from ehospital.modules.organization.application.services.schedule_availability import (
        ScheduleAvailabilityService,
    )
    from ehospital.modules.organization.infrastructure.schedule_repository import (
        PgLeaveRepository,
        PgScheduleRepository,
    )

    return ScheduleAvailabilityService(
        schedules=PgScheduleRepository(session),
        leaves=PgLeaveRepository(session),
        appointments=appointments,
    )


def build_service_catalogue(session: Any) -> ServiceCataloguePort:
    from ehospital.modules.organization.infrastructure.catalog_repository import (
        PgServiceCataloguePort,
    )

    return PgServiceCataloguePort(session)


__all__ = [
    "AddServicePriceCommand",
    "ConflictError",
    "HospitalSettings",
    "NotFoundError",
    "ScheduleAvailabilityPort",
    "ServiceCataloguePort",
    "ServiceCatalogService",
    "ServicePrice",
    "UpdateHospitalSettingsCommand",
    "build_schedule_availability",
    "build_service_catalogue",
]
