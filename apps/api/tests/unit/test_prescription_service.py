from datetime import date
from uuid import uuid4

import pytest

from ehospital.modules.clinical.application.service import PrescriptionService
from ehospital.modules.clinical.domain.ports import NullInteractionProvider
from ehospital.modules.clinical.domain.prescription import PrescriptionItem
from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.errors import AuthorizationError, NotFoundError


class FakePrescriptionRepository:
    def __init__(self, prescription=None, allergens=(), active=(), doctor_id=None):
        self.prescription = prescription
        self.allergens = allergens
        self.active = active
        self.doctor_id = doctor_id or uuid4()
        self.patient_id = uuid4()
        self.saved = None
        self.ingredients = {}

    def doctor_for_user(self, user_id, hospital_id):
        return self.doctor_id

    def add(self, prescription):
        self.prescription = prescription

    def get(self, prescription_id):
        return (
            self.prescription
            if self.prescription and self.prescription.id == prescription_id
            else None
        )

    def consultation_patient(self, consultation_id, hospital_id, branch_id):
        return self.patient_id

    def patient_accepts_care(self, patient_id, hospital_id, branch_id):
        return True

    def medicine_ingredient(self, medicine_id, hospital_id, branch_id):
        return self.ingredients.get(medicine_id, "amoxicillin")

    def save_finalized(self, prescription, expected_version, hospital_id, branch_id):
        self.saved = prescription

    def patient_allergens(self, hospital_id, branch_id, patient_id):
        return self.allergens

    def active_ingredients(self, hospital_id, branch_id, patient_id):
        return self.active


def actor(
    *,
    hospital_id=None,
    branch_id=None,
    permissions=frozenset({"clinical:prescription_create", "clinical:prescription_finalize"}),
):
    return ActingUser(
        uuid4(),
        hospital_id or uuid4(),
        branch_id or uuid4(),
        frozenset(),
        permissions,
        str(uuid4()),
    )


def item(ingredient="amoxicillin"):
    return PrescriptionItem.create(
        medicine_id=uuid4(),
        active_ingredient=ingredient,
        dose="500 mg",
        route="oral",
        frequency="TID",
        duration_days=5,
        prescribed_quantity="15",
        instructions=None,
    )


def create_prescription(service, current, repo, items=None):
    return service.create(
        actor=current,
        consultation_id=uuid4(),
        patient_id=repo.patient_id,
        prescriber_id=repo.doctor_id,
        valid_from=date(2026, 12, 20),
        valid_until=None,
        items=items or (item(),),
    )


def test_create_scopes_hospital_branch_and_audits_without_audit_dependency():
    current = actor()
    repo = FakePrescriptionRepository()
    service = PrescriptionService(
        prescriptions=repo, interaction_provider=NullInteractionProvider()
    )

    prescription = create_prescription(service, current, repo)

    assert prescription.hospital_id == current.hospital_id
    assert prescription.branch_id == current.branch_id
    assert repo.prescription == prescription


def test_create_resolves_active_ingredient_from_catalogue():
    current = actor()
    repo = FakePrescriptionRepository()
    medicine_id = uuid4()
    repo.ingredients[medicine_id] = "  Paracetamol  "
    service = PrescriptionService(
        prescriptions=repo, interaction_provider=NullInteractionProvider()
    )

    prescription = create_prescription(
        service,
        current,
        repo,
        items=(
            PrescriptionItem.create(
                medicine_id=medicine_id,
                active_ingredient="client-supplied-value",
                dose="500 mg",
                route="oral",
                frequency="TID",
                duration_days=5,
                prescribed_quantity="15",
                instructions=None,
            ),
        ),
    )

    assert prescription.items[0].active_ingredient == "paracetamol"


def test_create_rejects_unknown_medicine_and_patient_mismatch():
    current = actor()
    repo = FakePrescriptionRepository()
    fixed = item()
    repo.ingredients[fixed.medicine_id] = None
    service = PrescriptionService(
        prescriptions=repo, interaction_provider=NullInteractionProvider()
    )
    with pytest.raises(ValueError, match="medicine is not active"):
        create_prescription(service, current, repo, items=(fixed,))

    repo.ingredients = {}
    with pytest.raises(ValueError, match="consultation patient"):
        service.create(
            actor=current,
            consultation_id=uuid4(),
            patient_id=uuid4(),
            prescriber_id=repo.doctor_id,
            valid_from=date(2026, 12, 20),
            valid_until=None,
            items=(item(),),
        )


def test_finalize_runs_local_safety_checks_and_exposes_null_provider():
    current = actor()
    repo = FakePrescriptionRepository(allergens=("amoxicillin",), active=("ibuprofen",))
    service = PrescriptionService(
        prescriptions=repo, interaction_provider=NullInteractionProvider()
    )
    prescription = create_prescription(service, current, repo, items=(item(), item("ibuprofen")))

    with pytest.raises(ValueError, match="safety conflicts"):
        service.finalize(actor=current, prescription_id=prescription.id)
    assert repo.saved is None


def test_finalize_hides_cross_branch_prescription():
    current = actor()
    other = actor(hospital_id=current.hospital_id, branch_id=uuid4())
    repo = FakePrescriptionRepository()
    service = PrescriptionService(
        prescriptions=repo, interaction_provider=NullInteractionProvider()
    )
    prescription = create_prescription(service, current, repo)

    with pytest.raises(NotFoundError):
        service.finalize(actor=other, prescription_id=prescription.id)


def test_create_requires_permission():
    current = actor(permissions=frozenset())
    repo = FakePrescriptionRepository()
    service = PrescriptionService(
        prescriptions=repo, interaction_provider=NullInteractionProvider()
    )

    with pytest.raises(AuthorizationError):
        create_prescription(service, current, repo)


def test_create_requires_doctor_mapping():
    current = actor()
    repo = FakePrescriptionRepository()
    repo.doctor_for_user = lambda user_id, hospital_id: None
    service = PrescriptionService(
        prescriptions=repo, interaction_provider=NullInteractionProvider()
    )

    with pytest.raises(AuthorizationError, match="active doctor"):
        create_prescription(service, current, repo)
