"""Public contract of the Patient module.

Other modules and the API layer may import only from this file. Cross-module
dependencies go through identity/contracts.py and this file, never into patient
internals.
"""

from __future__ import annotations

from ehospital.modules.patient.application.commands import (
    OpenBreakGlassCommand,
    PatientMergeCommand,
    RegisterPatientCommand,
)
from ehospital.modules.patient.application.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from ehospital.modules.patient.application.services.access_service import PatientAccessService
from ehospital.modules.patient.application.services.consent_service import ConsentService
from ehospital.modules.patient.application.services.patient_service import PatientService
from ehospital.modules.patient.domain.patient import Patient
from ehospital.modules.patient.domain.value_objects import MRN, ConsentFlags, PatientStatus

__all__ = [
    "AuthorizationError",
    "ConflictError",
    "ConsentFlags",
    "ConsentService",
    "MRN",
    "NotFoundError",
    "OpenBreakGlassCommand",
    "Patient",
    "PatientAccessService",
    "PatientMergeCommand",
    "PatientService",
    "PatientStatus",
    "RegisterPatientCommand",
]
