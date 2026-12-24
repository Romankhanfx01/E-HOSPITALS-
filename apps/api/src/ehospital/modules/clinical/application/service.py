from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from ehospital.modules.clinical.domain.consultation import Addendum, Consultation, Diagnosis, Vital
from ehospital.modules.clinical.domain.ports import (
    ConsultationRepository,
    InteractionProvider,
    PrescriptionRepository,
)
from ehospital.modules.clinical.domain.prescription import (
    InteractionStatus,
    Prescription,
    PrescriptionItem,
    SafetyResult,
)
from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.modules.organization.application.services.base import AuditedService
from ehospital.shared.audit import AuditWriter


class ConsultationService(AuditedService):
    def __init__(
        self, consultations: ConsultationRepository, audit_writer: AuditWriter | None = None
    ):
        super().__init__(audit_writer)
        self.repo = consultations

    def _get(self, id: UUID, actor: ActingUser) -> Consultation:
        c = self.repo.get(id)
        if c is None or c.hospital_id != actor.hospital_id or c.branch_id != actor.branch_id:
            raise NotFoundError("Consultation not found")
        return c

    def _doctor_id(self, actor: ActingUser) -> UUID:
        doctor_id = self.repo.doctor_for_user(actor.user_id, actor.hospital_id)
        if doctor_id is None:
            raise AuthorizationError("Only an active doctor can perform this action")
        return doctor_id

    def worklist(self, actor: ActingUser) -> Sequence[Consultation]:
        self.require(actor, "clinical:consultation_view")
        doctor_id = self.repo.doctor_for_user(actor.user_id, actor.hospital_id)
        return self.repo.list_worklist(actor.hospital_id, actor.branch_id, doctor_id)

    def create(self, visit_id: UUID, doctor_id: UUID, actor: ActingUser) -> Consultation:
        self.require(actor, "clinical:consultation_manage")
        acting_doctor = self._doctor_id(actor)
        if doctor_id != acting_doctor:
            raise ValueError("doctor_id must match the authenticated doctor")
        if not self.repo.context_is_scoped(
            visit_id, acting_doctor, actor.hospital_id, actor.branch_id
        ):
            raise NotFoundError("Visit or doctor not found in current branch")
        if not self.repo.visit_patient_accepts_care(visit_id, actor.hospital_id, actor.branch_id):
            raise ValueError("Deceased or inactive patients cannot receive new consultations")
        c = Consultation.start(actor.hospital_id, actor.branch_id, visit_id, acting_doctor)
        self.repo.add(c)
        self.audit(actor, "consultation:create", "consultations", c.id)
        return c

    def update_draft(
        self,
        *,
        consultation_id: UUID,
        note_text: str | None,
        assessment: str | None,
        plan: str | None,
        expected_version: int,
        actor: ActingUser,
    ) -> Consultation:
        self.require(actor, "clinical:consultation_manage")
        c = self._get(consultation_id, actor)
        if c.doctor_id != self._doctor_id(actor):
            raise ValueError("only the assigned doctor may update the consultation")
        if expected_version != c.version:
            raise ConflictError("Consultation was modified concurrently; retry")
        updated = c.update_draft(note_text=note_text, assessment=assessment, plan=plan)
        self.repo.save(updated, c.version)
        self.audit(
            actor,
            "consultation:draft_update",
            "consultations",
            c.id,
            before={"version": c.version},
            after={"version": updated.version, "status": updated.status.value},
        )
        return updated

    def add_vital(
        self,
        consultation_id: UUID,
        vital_type: str,
        value_numeric: float | None,
        value_text: str | None,
        unit: str | None,
        measured_at: datetime,
        actor: ActingUser,
    ) -> Vital:
        self.require(actor, "clinical:consultation_manage")
        c = self._get(consultation_id, actor)
        if c.status.value == "FINAL":
            raise ValueError("finalized consultation is immutable")
        if value_numeric is None and not (value_text or "").strip():
            raise ValueError("vital value is required")
        v = Vital(
            uuid4(), c.id, vital_type, value_numeric, value_text, unit, measured_at, actor.user_id
        )
        self.repo.add_vital(v, c.visit_id, actor.hospital_id, actor.branch_id)
        self.audit(actor, "consultation:vital_add", "vital_signs", v.id)
        return v

    def add_diagnosis(
        self,
        consultation_id: UUID,
        code: str,
        description: str,
        is_primary: bool,
        actor: ActingUser,
    ) -> Diagnosis:
        self.require(actor, "clinical:consultation_manage")
        c = self._get(consultation_id, actor)
        if c.status.value == "FINAL":
            raise ValueError("finalized consultation is immutable")
        if not code.upper().strip():
            raise ValueError("ICD-10 code is required")
        d = Diagnosis(uuid4(), c.id, code.upper().strip(), description.strip(), is_primary)
        self.repo.add_diagnosis(d, actor.hospital_id, actor.branch_id)
        self.audit(actor, "consultation:diagnosis_add", "diagnoses", d.id)
        return d

    def finalize(self, consultation_id: UUID, actor: ActingUser) -> Consultation:
        self.require(actor, "clinical:consultation_finalize")
        c = self._get(consultation_id, actor)
        if c.doctor_id != self._doctor_id(actor):
            raise ValueError("only assigned doctor may finalize")
        updated = c.finalize()
        self.repo.save(updated, c.version)
        self.audit(actor, "consultation:finalize", "consultations", c.id, after={"status": "FINAL"})
        return updated

    def add_addendum(
        self, consultation_id: UUID, reason: str, text: str, actor: ActingUser
    ) -> Addendum:
        self.require(actor, "clinical:consultation_addendum")
        c = self._get(consultation_id, actor)
        if c.status.value != "FINAL":
            raise ValueError("addendum requires finalized consultation")
        if not reason.strip() or not text.strip():
            raise ValueError("reason and addendum text are required")
        a = Addendum(
            uuid4(), c.id, actor.user_id, reason.strip(), text.strip(), datetime.now().astimezone()
        )
        self.repo.add_addendum(a, actor.hospital_id, actor.branch_id)
        self.audit(actor, "consultation:addendum", "consultation_addenda", a.id, reason=reason)
        return a


class PrescriptionService(AuditedService):
    """Scoped, audited e-prescription use cases (ADR-010 interaction boundary)."""

    def __init__(
        self,
        *,
        prescriptions: PrescriptionRepository,
        interaction_provider: InteractionProvider,
        consultations: ConsultationRepository | None = None,
        audit_writer: AuditWriter | None = None,
    ) -> None:
        super().__init__(audit_writer)
        self._prescriptions = prescriptions
        self._consultations = consultations
        self._interaction_provider = interaction_provider

    def _doctor_id(self, actor: ActingUser) -> UUID:
        doctor_id = self._prescriptions.doctor_for_user(actor.user_id, actor.hospital_id)
        if doctor_id is None:
            raise AuthorizationError("Only an active doctor can perform this action")
        return doctor_id

    def create(
        self,
        *,
        actor: ActingUser,
        consultation_id: UUID,
        patient_id: UUID,
        prescriber_id: UUID,
        valid_from: date,
        valid_until: date | None,
        items: tuple[PrescriptionItem, ...],
    ) -> Prescription:
        self.require(actor, "clinical:prescription_create")
        acting_doctor = self._doctor_id(actor)
        if prescriber_id != acting_doctor:
            raise ValueError("only the prescriber may create a prescription")
        if self._consultations is not None:
            consultation = self._consultations.get(consultation_id)
            if (
                consultation is None
                or consultation.hospital_id != actor.hospital_id
                or consultation.branch_id != actor.branch_id
                or consultation.doctor_id != acting_doctor
            ):
                raise NotFoundError("Consultation not found")
        bound_patient = self._prescriptions.consultation_patient(
            consultation_id, actor.hospital_id, actor.branch_id
        )
        if bound_patient is None or bound_patient != patient_id:
            raise ValueError("prescription patient must match the consultation patient")
        if not self._prescriptions.patient_accepts_care(
            patient_id, actor.hospital_id, actor.branch_id
        ):
            raise ValueError("Deceased or inactive patients cannot receive new prescriptions")
        resolved: list[PrescriptionItem] = []
        for item in items:
            ingredient = self._prescriptions.medicine_ingredient(
                item.medicine_id, actor.hospital_id, actor.branch_id
            )
            if not ingredient:
                raise ValueError("medicine is not active or not found in this hospital")
            resolved.append(replace(item, active_ingredient=ingredient.strip().lower()))
        prescription = Prescription.draft(
            hospital_id=actor.hospital_id,
            branch_id=actor.branch_id,
            consultation_id=consultation_id,
            patient_id=patient_id,
            prescriber_id=prescriber_id,
            valid_from=valid_from,
            valid_until=valid_until,
            items=tuple(resolved),
        )
        self._prescriptions.add(prescription)
        self.audit(actor, "prescription:create", "prescriptions", prescription.id)
        return prescription

    def finalize(self, *, actor: ActingUser, prescription_id: UUID) -> Prescription:
        self.require(actor, "clinical:prescription_finalize")
        prescription = self._prescriptions.get(prescription_id)
        if (
            prescription is None
            or prescription.hospital_id != actor.hospital_id
            or prescription.branch_id != actor.branch_id
        ):
            raise NotFoundError("Prescription not found")
        if prescription.prescriber_id != self._doctor_id(actor):
            raise ValueError("only the prescriber may finalize a prescription")
        if not self._prescriptions.patient_accepts_care(
            prescription.patient_id, actor.hospital_id, actor.branch_id
        ):
            raise ValueError("Deceased or inactive patients cannot finalize prescriptions")

        allergens = {
            allergen.strip().lower()
            for allergen in self._prescriptions.patient_allergens(
                actor.hospital_id, actor.branch_id, prescription.patient_id
            )
        }
        ingredients = tuple(item.active_ingredient.strip().lower() for item in prescription.items)
        active_ingredients = {
            ingredient.strip().lower()
            for ingredient in self._prescriptions.active_ingredients(
                actor.hospital_id, actor.branch_id, prescription.patient_id
            )
        }
        interaction_status, interaction_message = self._interaction_provider.check(ingredients)
        safety = SafetyResult(
            allergy_conflicts=tuple(sorted(set(ingredients) & allergens)),
            duplicate_therapy=tuple(sorted(set(ingredients) & active_ingredients)),
            interaction_status=InteractionStatus(interaction_status),
            interaction_message=interaction_message,
        )
        finalized = prescription.finalize(
            actor_id=actor.user_id,
            now=datetime.now(UTC),
            safety=safety,
        )
        self._prescriptions.save_finalized(
            finalized,
            expected_version=prescription.version,
            hospital_id=actor.hospital_id,
            branch_id=actor.branch_id,
        )
        self.audit(
            actor,
            "prescription:finalize",
            "prescriptions",
            finalized.id,
            before={"status": prescription.status.value},
            after={
                "status": finalized.status.value,
                "interaction_status": safety.interaction_status.value,
            },
        )
        return finalized
