"""Care-relationship scoping and reasoned, time-limited break-glass access (RBAC-003)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.patient.application.errors import AuthorizationError, NotFoundError
from ehospital.modules.patient.application.services.base import AuditedService
from ehospital.modules.patient.domain.ports import (
    BreakGlassRepository,
    CareRelationshipRepository,
    PatientRepository,
)
from ehospital.modules.patient.domain.value_objects import BreakGlassEvent
from ehospital.shared.audit import AuditWriter
from ehospital.shared.time import utc_now

DEFAULT_WINDOW_MINUTES = 30
MIN_WINDOW_MINUTES = 1
MAX_WINDOW_MINUTES = 60


class PatientAccessService(AuditedService):
    def __init__(
        self,
        *,
        patient_repo: PatientRepository,
        care_repo: CareRelationshipRepository,
        break_glass_repo: BreakGlassRepository,
        audit_writer: AuditWriter | None = None,
        window_minutes: int = DEFAULT_WINDOW_MINUTES,
    ) -> None:
        super().__init__(audit_writer)
        if not MIN_WINDOW_MINUTES <= window_minutes <= MAX_WINDOW_MINUTES:
            raise ValueError("Break-glass window must be between 1 and 60 minutes")
        self._patients = patient_repo
        self._care = care_repo
        self._break_glass = break_glass_repo
        self._window_minutes = window_minutes

    def assert_can_view(
        self,
        patient_id: UUID,
        actor: ActingUser,
        reason: str,
        *,
        window_minutes: int | None = None,
        now: datetime | None = None,
    ) -> None:
        patient = self._patients.get(patient_id)
        if (
            patient is None
            or patient.hospital_id != actor.hospital_id
            or patient.branch_id != actor.branch_id
        ):
            raise NotFoundError("Patient not found")

        if actor.can("patient:read") and self._care.has(patient_id, actor.user_id):
            return

        minutes = self._window_minutes if window_minutes is None else window_minutes
        stated_reason = (reason or "").strip()
        if stated_reason and actor.can("patient:break_glass"):
            moment = now or utc_now()
            event = BreakGlassEvent.open(
                hospital_id=actor.hospital_id,
                patient_id=patient_id,
                actor_user_id=actor.user_id,
                reason=stated_reason,
                window_minutes=minutes,
                now=moment,
            )
            self._break_glass.add(event)
            self.audit(
                actor,
                "break_glass:access",
                "patients",
                patient_id,
                after={
                    "window_minutes": minutes,
                    "expires_at": event.expires_at.isoformat(),
                },
                reason=stated_reason,
            )
            return

        raise AuthorizationError(
            "Access denied: no care relationship and no valid break-glass reason"
        )

    def active_window(
        self,
        patient_id: UUID,
        actor: ActingUser,
        *,
        now: datetime | None = None,
    ) -> BreakGlassEvent | None:
        moment = now or utc_now()
        return self._break_glass.active(patient_id, actor.user_id, moment)
