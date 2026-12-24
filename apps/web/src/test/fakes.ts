import type { Schemas } from "../../../../packages/api-contract/src";

export function tokenPair(overrides: Partial<Schemas["ehospital__modules__identity__api__schemas__TokenResponse"]> = {}): Schemas["ehospital__modules__identity__api__schemas__TokenResponse"] {
  return {
    access_token: "access-token",
    refresh_token: "refresh-token",
    access_expires_at: 1_800_000_000,
    refresh_expires_at: 1_800_360_000,
    session_id: "22222222-2222-2222-2222-222222222222",
    token_type: "Bearer",
    must_change_password: false,
    warnings: [],
    ...overrides,
  };
}

export function user(
  overrides: Partial<Schemas["UserResponse"]> = {},
): Schemas["UserResponse"] {
  return {
    id: "11111111-1111-1111-1111-111111111111",
    username: "reception.1",
    email: "reception@hospital.pk",
    full_name: "Synthetic Receptionist",
    status: "ACTIVE",
    hospital_id: "33333333-3333-3333-3333-333333333333",
    branch_id: "44444444-4444-4444-4444-444444444444",
    has_totp: false,
    must_change_password: false,
    roles: ["receptionist"],
    permissions: ["patient:read"],
    departments: ["Reception"],
    last_login_at: null,
    created_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export function patientSummary(overrides: Partial<Schemas["PatientSummary"]> = {}): Schemas["PatientSummary"] {
  return {
    id: "55555555-5555-5555-5555-555555555555",
    mrn: "HOSP-2026-000001",
    full_name: "Synthetic Patient",
    age: "32 years",
    gender: "F",
    father_name: "Synthetic Father",
    mobile_last4: "1234",
    status: "ACTIVE",
    is_temporary: false,
    ...overrides,
  };
}

export function patientResponse(overrides: Partial<Schemas["PatientResponse"]> = {}): Schemas["PatientResponse"] {
  return {
    ...patientSummary(),
    branch_id: "44444444-4444-4444-4444-444444444444",
    date_of_birth: "1994-01-15",
    estimated_age: null,
    cnic_last4: "6789",
    city: "Karachi",
    address: null,
    guardian_name: null,
    guardian_relation: null,
    consents: [],
    version: 1,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}
