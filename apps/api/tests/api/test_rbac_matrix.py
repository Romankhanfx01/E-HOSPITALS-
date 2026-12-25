"""Phase 1 RBAC matrix: every API route maps to server-enforced permissions.

The matrix is the executable counterpart of ``docs/security/phase-1-rbac-matrix.md``.
It fails if a route is added without an entry here, if an anonymous request is
accepted, or if a permission denial is not recorded in the append-only audit log.
"""

from __future__ import annotations

import re
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ehospital.main import create_app
from ehospital.modules.identity.api.dependencies import (
    CurrentUser,
    get_audit_writer,
    get_current_user,
    get_db,
)
from org_fakes import MemoryAuditWriter

MATRIX: dict[tuple[str, str], tuple[str, ...]] = {
    ("DELETE", "/api/v1/organization/departments/{department_id}"): ("organization:manage",),
    ("DELETE", "/api/v1/organization/services/{service_id}"): ("organization:manage",),
    ("DELETE", "/api/v1/roles/{role_id}/users/{user_id}"): ("user:manage", "role:manage"),
    ("GET", "/api/v1/auth/me"): (),
    ("GET", "/api/v1/auth/sessions"): (),
    ("GET", "/api/v1/organization/branches"): ("organization:read",),
    ("GET", "/api/v1/organization/departments"): ("organization:read",),
    ("GET", "/api/v1/organization/doctors"): ("organization:read",),
    ("GET", "/api/v1/organization/doctors/credential-alerts"): ("organization:read",),
    ("GET", "/api/v1/organization/hospital"): ("organization:read",),
    ("GET", "/api/v1/organization/hospital/settings"): ("organization:read",),
    ("GET", "/api/v1/organization/hospital/settings/history"): ("organization:read",),
    ("GET", "/api/v1/organization/services"): ("organization:read",),
    ("GET", "/api/v1/organization/services/{service_id}/price"): ("organization:read",),
    ("GET", "/api/v1/organization/services/{service_id}/prices"): ("organization:read",),
    ("GET", "/api/v1/organization/staff"): ("organization:read",),
    ("GET", "/api/v1/patients/search"): ("patient:read",),
    ("GET", "/api/v1/patients/{patient_id}"): ("patient:read",),
    ("GET", "/api/v1/patients/{patient_id}/duplicates"): ("patient:read",),
    ("GET", "/api/v1/patients/{patient_id}/timeline"): ("patient:read",),
    ("GET", "/api/v1/permissions"): ("role:manage",),
    ("GET", "/api/v1/roles"): ("role:manage",),
    ("GET", "/api/v1/users"): ("user:manage",),
    ("GET", "/api/v1/users/{user_id}"): ("user:manage",),
    ("GET", "/api/v1/users/{user_id}/login-history"): ("user:manage",),
    ("PATCH", "/api/v1/organization/branches/{branch_id}"): ("organization:manage",),
    ("PATCH", "/api/v1/organization/departments/{department_id}"): ("organization:manage",),
    ("PATCH", "/api/v1/organization/doctors/{doctor_id}"): ("organization:manage",),
    ("PATCH", "/api/v1/organization/hospital/profile"): ("organization:manage",),
    ("PATCH", "/api/v1/organization/services/{service_id}"): ("organization:manage",),
    ("PATCH", "/api/v1/organization/staff/{staff_id}"): ("organization:manage",),
    ("PATCH", "/api/v1/patients/{patient_id}"): ("patient:write",),
    ("POST", "/api/v1/auth/change-password"): (),
    ("POST", "/api/v1/auth/login"): (),
    ("POST", "/api/v1/auth/logout"): (),
    ("POST", "/api/v1/auth/refresh"): (),
    ("POST", "/api/v1/auth/sessions/revoke-all"): (),
    ("POST", "/api/v1/auth/totp/disable"): (),
    ("POST", "/api/v1/auth/totp/enroll"): (),
    ("POST", "/api/v1/auth/totp/enroll/begin"): (),
    ("POST", "/api/v1/organization/branches"): ("organization:manage",),
    ("POST", "/api/v1/organization/branches/{branch_id}/deactivate"): ("organization:manage",),
    ("POST", "/api/v1/organization/departments"): ("organization:manage",),
    ("POST", "/api/v1/organization/departments/{department_id}/deactivate"): (
        "organization:manage",
    ),
    ("POST", "/api/v1/organization/doctors"): ("organization:manage",),
    ("POST", "/api/v1/organization/doctors/{doctor_id}/deactivate"): ("organization:manage",),
    ("POST", "/api/v1/organization/services"): ("organization:manage",),
    ("POST", "/api/v1/organization/services/{service_id}/deactivate"): ("organization:manage",),
    ("POST", "/api/v1/organization/services/{service_id}/prices"): ("organization:manage",),
    ("POST", "/api/v1/organization/staff"): ("organization:manage",),
    ("POST", "/api/v1/organization/staff/{staff_id}/deactivate"): ("organization:manage",),
    ("POST", "/api/v1/patients/"): ("patient:write",),
    ("POST", "/api/v1/patients/merge"): ("patient:merge", "organization:manage"),
    ("POST", "/api/v1/patients/temporary"): ("patient:emergency",),
    ("POST", "/api/v1/patients/{patient_id}/break-glass"): ("patient:break_glass",),
    ("POST", "/api/v1/patients/{patient_id}/consents"): ("patient:write",),
    ("POST", "/api/v1/patients/{patient_id}/deceased"): ("patient:write",),
    ("POST", "/api/v1/roles"): ("role:manage",),
    ("POST", "/api/v1/roles/{role_id}/users/{user_id}"): ("user:manage", "role:manage"),
    ("POST", "/api/v1/users"): ("user:manage",),
    ("POST", "/api/v1/users/{user_id}/deactivate"): ("user:manage",),
    ("POST", "/api/v1/users/{user_id}/reset-password"): ("user:manage",),
    ("POST", "/api/v1/users/{user_id}/unlock"): ("user:manage",),
    ("PUT", "/api/v1/organization/hospital/settings"): ("organization:manage",),
    ("PUT", "/api/v1/roles/{role_id}/permissions"): ("role:manage",),
    # Phase 2 OPD routes
    ("GET", "/api/v1/reception/appointments"): ("reception:appointment_manage",),
    ("POST", "/api/v1/reception/appointments"): ("reception:appointment_manage",),
    (
        "POST",
        "/api/v1/reception/appointments/{appointment_id}/cancel",
    ): ("reception:appointment_manage",),
    (
        "POST",
        "/api/v1/reception/appointments/{appointment_id}/no-show",
    ): ("reception:appointment_manage",),
    (
        "POST",
        "/api/v1/reception/appointments/{appointment_id}/reschedule",
    ): ("reception:appointment_manage",),
    ("POST", "/api/v1/reception/visits"): ("reception:visit_manage",),
    ("GET", "/api/v1/reception/queue"): ("reception:queue_read",),
    ("POST", "/api/v1/reception/queue/tokens"): ("reception:queue_manage",),
    (
        "POST",
        "/api/v1/reception/queue/tokens/{token_id}/transition",
    ): ("reception:queue_manage",),
    ("GET", "/api/v1/clinical/consultations"): ("clinical:consultation_view",),
    ("POST", "/api/v1/clinical/consultations"): ("clinical:consultation_manage",),
    ("PATCH", "/api/v1/clinical/consultations/{consultation_id}"): (
        "clinical:consultation_manage",
    ),
    (
        "POST",
        "/api/v1/clinical/consultations/{consultation_id}/vitals",
    ): ("clinical:consultation_manage",),
    (
        "POST",
        "/api/v1/clinical/consultations/{consultation_id}/diagnoses",
    ): ("clinical:consultation_manage",),
    (
        "POST",
        "/api/v1/clinical/consultations/{consultation_id}/finalize",
    ): ("clinical:consultation_finalize",),
    (
        "POST",
        "/api/v1/clinical/consultations/{consultation_id}/addenda",
    ): ("clinical:consultation_addendum",),
    ("POST", "/api/v1/clinical/prescriptions"): ("clinical:prescription_create",),
    (
        "POST",
        "/api/v1/clinical/prescriptions/{prescription_id}/finalize",
    ): ("clinical:prescription_finalize",),
    ("GET", "/api/v1/medicines"): ("medicine:read",),
    ("POST", "/api/v1/medicines"): ("medicine:manage",),
    ("PATCH", "/api/v1/medicines/{medicine_id}"): ("medicine:manage",),
    (
        "POST",
        "/api/v1/medicines/{medicine_id}/deactivate",
    ): ("medicine:manage",),
    ("POST", "/api/v1/orders"): ("order:create",),
    # Phase 3.1 laboratory catalogue routes
    ("GET", "/api/v1/lab/tests"): ("lab:catalogue_read",),
    ("POST", "/api/v1/lab/tests"): ("lab:catalogue_manage",),
    ("PATCH", "/api/v1/lab/tests/{lab_test_id}"): ("lab:catalogue_manage",),
    ("POST", "/api/v1/lab/tests/{lab_test_id}/deactivate"): ("lab:catalogue_manage",),
    ("GET", "/api/v1/lab/profiles"): ("lab:catalogue_read",),
    ("POST", "/api/v1/lab/profiles"): ("lab:catalogue_manage",),
    ("PATCH", "/api/v1/lab/profiles/{lab_profile_id}"): ("lab:catalogue_manage",),
    ("GET", "/api/v1/lab/parameters"): ("lab:catalogue_read",),
    ("POST", "/api/v1/lab/parameters"): ("lab:catalogue_manage",),
    ("PATCH", "/api/v1/lab/parameters/{parameter_id}"): ("lab:catalogue_manage",),
    ("GET", "/api/v1/lab/reference-ranges"): ("lab:catalogue_read",),
    ("POST", "/api/v1/lab/reference-ranges"): ("lab:catalogue_manage",),
    ("GET", "/api/v1/lab/imports"): ("lab:catalogue_read",),
    ("POST", "/api/v1/lab/imports"): ("lab:catalogue_manage",),
    ("POST", "/api/v1/lab/imports/{import_id}/approve"): ("lab:catalogue_approve",),
    ("POST", "/api/v1/lab/imports/{import_id}/reject"): ("lab:catalogue_approve",),
    # Phase 3.2 laboratory orders
    ("GET", "/api/v1/lab/orders"): ("lab:order_read",),
    ("POST", "/api/v1/lab/orders"): ("lab:order_manage",),
    ("GET", "/api/v1/lab/orders/{order_id}"): ("lab:order_read",),
    ("POST", "/api/v1/lab/orders/{order_id}/cancel"): ("lab:order_manage",),
    # Phase 3.3 laboratory samples
    ("POST", "/api/v1/lab/samples"): ("lab:sample_manage",),
    ("GET", "/api/v1/lab/samples/{sample_id}"): ("lab:sample_read",),
    ("POST", "/api/v1/lab/samples/{sample_id}/receive"): ("lab:sample_manage",),
    ("POST", "/api/v1/lab/samples/{sample_id}/reject"): ("lab:sample_manage",),
    ("POST", "/api/v1/lab/samples/{sample_id}/recollect"): ("lab:sample_manage",),
    # Phase 3.4 laboratory results
    ("GET", "/api/v1/lab/results"): ("lab:result_read",),
    ("POST", "/api/v1/lab/results"): ("lab:result_enter",),
    ("GET", "/api/v1/lab/results/{result_id}"): ("lab:result_read",),
    ("POST", "/api/v1/lab/results/{result_id}/submit"): ("lab:result_enter",),
    ("POST", "/api/v1/lab/results/{result_id}/verify"): ("lab:result_verify",),
    ("POST", "/api/v1/lab/results/{result_id}/amend"): ("lab:result_amend",),
    ("POST", "/api/v1/lab/results/{result_id}/cancel"): ("lab:result_amend",),
    # Phase 3.5 laboratory critical values
    ("POST", "/api/v1/lab/critical"): ("lab:critical_manage",),
    ("GET", "/api/v1/lab/critical/unacknowledged"): ("lab:critical_read",),
    ("GET", "/api/v1/lab/critical/{critical_value_id}"): ("lab:critical_read",),
    ("POST", "/api/v1/lab/critical/{critical_value_id}/acknowledge"): ("lab:critical_acknowledge",),
    ("POST", "/api/v1/lab/critical/{critical_value_id}/resolve"): ("lab:critical_acknowledge",),
    # Phase 3.6 laboratory quality control
    ("POST", "/api/v1/lab/qc"): ("lab:qc_manage",),
    ("GET", "/api/v1/lab/qc"): ("lab:qc_read",),
    ("GET", "/api/v1/lab/qc/{qc_record_id}"): ("lab:qc_read",),
    ("POST", "/api/v1/lab/qc/{qc_record_id}/resolve"): ("lab:qc_resolve",),
    ("POST", "/api/v1/lab/qc/{qc_record_id}/override"): ("lab:qc_override",),
    # Phase 3.6 laboratory reports (LAB-005, LAB-006, LAB-009)
    ("GET", "/api/v1/lab/reports"): ("lab:report_read",),
    ("GET", "/api/v1/lab/reports/verify"): ("lab:report_read",),
    ("GET", "/api/v1/lab/reports/{report_id}"): ("lab:report_read",),
    ("GET", "/api/v1/lab/reports/{report_id}/pdf"): ("lab:report_read",),
    ("GET", "/api/v1/lab/published/results"): ("lab:publish_read",),
    ("GET", "/api/v1/lab/published/reports/{report_id}"): ("lab:publish_read",),
    # Phase 3.6 laboratory critical alerts (LAB-007, LAB-008)
    ("GET", "/api/v1/lab/critical/escalations"): ("lab:critical_escalation_read",),
    ("GET", "/api/v1/lab/critical/{critical_value_id}/deliveries"): ("lab:critical_read",),
    ("GET", "/api/v1/lab/notifications"): ("lab:notification_read",),
    ("POST", "/api/v1/lab/notifications/{notification_id}/acknowledge"): ("lab:notification_read",),
    ("GET", "/api/v1/pharmacy/medicines"): ("medicine:read",),
    ("PATCH", "/api/v1/pharmacy/medicines/{medicine_id}"): ("medicine:manage",),
    ("GET", "/api/v1/pharmacy/medicine-units"): ("medicine:read",),
    ("POST", "/api/v1/pharmacy/medicine-units"): ("medicine:manage",),
    ("GET", "/api/v1/pharmacy/stock"): ("pharmacy:stock_read",),
    ("GET", "/api/v1/pharmacy/batches"): ("pharmacy:stock_read",),
    ("POST", "/api/v1/pharmacy/batches/quarantine"): ("pharmacy:stock_manage",),
    ("GET", "/api/v1/pharmacy/stock/transactions"): ("pharmacy:stock_read",),
    ("POST", "/api/v1/pharmacy/stock/corrections"): ("pharmacy:stock_manage",),
    ("POST", "/api/v1/pharmacy/purchases"): ("pharmacy:purchase_manage",),
    ("GET", "/api/v1/pharmacy/purchases"): ("pharmacy:purchase_read",),
    ("GET", "/api/v1/pharmacy/dispensings/queue"): ("pharmacy:dispense_read",),
    ("POST", "/api/v1/pharmacy/dispensings"): (
        "pharmacy:dispense_manage",
        "pharmacy:dispense_verify",
    ),
    ("GET", "/api/v1/pharmacy/dispensings/{dispensing_id}"): ("pharmacy:dispense_read",),
    ("POST", "/api/v1/pharmacy/sales"): ("pharmacy:sale_manage",),
    ("GET", "/api/v1/pharmacy/sales"): ("pharmacy:sale_read",),
    ("GET", "/api/v1/pharmacy/sales/{sale_id}/receipt"): ("pharmacy:sale_read",),
    ("GET", "/api/v1/pharmacy/sales/{sale_id}/labels"): ("pharmacy:sale_read",),
    ("POST", "/api/v1/pharmacy/returns"): ("pharmacy:return_manage",),
    ("GET", "/api/v1/pharmacy/returns"): ("pharmacy:return_read",),
    ("POST", "/api/v1/pharmacy/returns/{return_id}/resolve"): ("pharmacy:return_manage",),
    ("GET", "/api/v1/pharmacy/controlled-drug-register"): ("pharmacy:controlled_read",),
    ("POST", "/api/v1/pharmacy/controlled-drug-register/entries"): ("pharmacy:controlled_manage",),
    ("GET", "/api/v1/pharmacy/alerts"): ("pharmacy:alert_read",),
    # Phase 5 radiology (RAD-001..005)
    ("GET", "/api/v1/radiology/records"): ("radiology:read",),
    ("POST", "/api/v1/radiology/records"): ("radiology:manage",),
    ("GET", "/api/v1/radiology/records/{radiology_id}"): ("radiology:read",),
    ("POST", "/api/v1/radiology/records/{radiology_id}/report"): ("radiology:report",),
    ("POST", "/api/v1/radiology/records/{radiology_id}/refund"): ("radiology:refund",),
    ("POST", "/api/v1/radiology/records/{radiology_id}/delete"): ("radiology:manage",),
}

PUBLIC = {
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/totp/enroll/begin"),
}

HOSPITAL = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
BRANCH = UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
USER = UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")


def _concrete(path: str) -> str:
    """Replace every route template parameter with a synthetic UUID."""
    return re.sub(r"\{[^}]+\}", lambda _: str(uuid4()), path)


class NoPermissionWorld:
    def __init__(self) -> None:
        self.app: FastAPI = create_app()
        self.audit = MemoryAuditWriter()

        class Session:
            def commit(self) -> None:
                return None

            def rollback(self) -> None:
                return None

            def close(self) -> None:
                return None

        self.current = CurrentUser(
            user_id=USER,
            session_id=uuid4(),
            hospital_id=HOSPITAL,
            branch_id=BRANCH,
            roles=["unprivileged"],
            permissions=frozenset(),
        )
        self.app.dependency_overrides[get_db] = lambda: Session()
        self.app.dependency_overrides[get_audit_writer] = lambda: self.audit
        self.app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(self.app)


@pytest.fixture
def world() -> NoPermissionWorld:
    return NoPermissionWorld()


def test_matrix_covers_every_api_route() -> None:
    paths = create_app().openapi()["paths"]
    actual = {
        (method.upper(), path)
        for path, operations in paths.items()
        if path.startswith("/api/v1")
        for method in operations
        if method in {"get", "post", "put", "patch", "delete"}
    }
    assert actual == set(MATRIX), (
        f"undocumented: {actual - set(MATRIX)}; stale: {set(MATRIX) - actual}"
    )


def test_all_protected_routes_reject_anonymous_requests() -> None:
    client = TestClient(create_app())
    for method, path in sorted(set(MATRIX) - PUBLIC):
        url = _concrete(path)
        if method == "GET":
            params = {"q": "Synthetic"} if path.endswith("/search") else None
            response = client.get(url, params=params)
        elif method == "DELETE":
            response = client.delete(url)
        else:
            response = getattr(client, method.lower())(url, json={})
        assert response.status_code == 401, (method, path, response.status_code)


# Every route that requires at least one specific permission must deny an
# actor who has none of them, on every HTTP verb — not only on a few GETs.
# Routes with an empty permission tuple (auth/me, sessions, logout, TOTP) are
# authenticated but intentionally have no extra permission gate; they are
# excluded here and still covered by the anonymous-401 test above.
DENIAL_CASES = [
    ((method, path), required)
    for (method, path), required in sorted(MATRIX.items())
    if required and (method, path) not in PUBLIC
]


@pytest.mark.parametrize(
    ("route", "required"),
    DENIAL_CASES,
    ids=[f"{method} {path}" for (method, path), _ in DENIAL_CASES],
)
def test_denials_return_403_and_are_audited(
    world: NoPermissionWorld,
    route: tuple[str, str],
    required: tuple[str, ...],
) -> None:
    method, path = route
    url = _concrete(path)
    before = len(world.audit.events)
    if method == "GET":
        params = {"q": "Synthetic"} if path.endswith("/search") else None
        response = world.client.get(url, params=params)
    elif method == "DELETE":
        response = world.client.delete(url)
    else:
        response = getattr(world.client, method.lower())(url, json={})
    assert response.status_code == 403, (method, path, response.status_code)
    assert response.json()["code"] == "FORBIDDEN"
    assert len(world.audit.events) == before + 1
    denial = world.audit.events[-1]
    assert denial.action == "access:denied"
    missing = (denial.after or {})["missing"]
    assert set(required) <= set(missing), (route, required, missing)
