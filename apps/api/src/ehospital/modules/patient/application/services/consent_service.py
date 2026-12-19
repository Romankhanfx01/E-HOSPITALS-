"""Consent capture with guardian protection for minors (REC-008)."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.patient.application.commands import RecordConsentCommand
from ehospital.modules.patient.application.errors import NotFoundError
from ehospital.modules.patient.application.services.base import AuditedService
from ehospital.modules.patient.application.services.events import emit_patient_event
from ehospital.modules.patient.domain.patient import Patient
from ehospital.modules.patient.domain.ports import ConsentRepository, PatientRepository
from ehospital.modules.patient.domain.value_objects import Consent
from ehospital.shared.audit import AuditWriter
from ehospital.shared.outbox import OutboxRepository
from ehospital.shared.time import business_date


class ConsentService(AuditedService):
    def __init__(
        self,
        *,
        patient_repo: PatientRepository,
        consent_repo: ConsentRepository,
        audit_writer: AuditWriter | None = None,
        outbox: OutboxRepository | None = None,
    ) -> None:
        super().__init__(audit_writer)
        self._patients = patient_repo
        self._consents = consent_repo
        self._outbox = outbox

    def _owned(self, patient_id: UUID, actor: ActingUser) -> Patient:
        patient = self._patients.get(patient_id)
        if (
            patient is None
            or patient.hospital_id != actor.hospital_id
            or patient.branch_id != actor.branch_id
        ):
            raise NotFoundError("Patient not found")
        return patient

    def record(self, cmd: RecordConsentCommand, actor: ActingUser) -> Consent:
        self.require(actor, "patient:write")
        patient = self._owned(cmd.patient_id, actor)
        if patient.is_minor and not (patient.guardian_name and patient.guardian_cnic_last4):
            raise ValueError("Guardian details are required before consent for a minor")
        cmd.flags.validate()
        consent = Consent.record(
            patient_id=cmd.patient_id,
            flags=cmd.flags,
            recorded_on=business_date(),
            captured_by=actor.user_id,
            reason=cmd.reason,
        )
        self._consents.add(consent)
        self.audit(
            actor,
            "patient:consent",
            "patient_consents",
            consent.id,
            after={
                "patient_id": str(consent.patient_id),
                "treatment": consent.flags.treatment,
                "sms": consent.flags.sms,
                "whatsapp": consent.flags.whatsapp,
                "data_sharing": consent.flags.data_sharing,
                "recorded_on": consent.recorded_on.isoformat(),
            },
            reason=cmd.reason,
        )
        emit_patient_event(
            self._outbox,
            actor,
            "patient.consent_recorded",
            patient,
            extra={
                "consent_id": str(consent.id),
                "treatment": consent.flags.treatment,
                "sms": consent.flags.sms,
                "whatsapp": consent.flags.whatsapp,
                "data_sharing": consent.flags.data_sharing,
            },
        )
        return consent

    def list_for_patient(self, patient_id: UUID, actor: ActingUser) -> Sequence[Consent]:
        self.require(actor, "patient:read")
        self._owned(patient_id, actor)
        return self._consents.list_for_patient(patient_id)
