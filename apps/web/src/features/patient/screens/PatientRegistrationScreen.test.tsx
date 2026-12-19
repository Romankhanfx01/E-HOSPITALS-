// @screen REC-01 — registration, duplicate warning and safe error handling.
import { screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ApiClient } from "../../../../../../packages/api-contract/src";
import { jsonResponse, patientResponse, tokenPair, user } from "../../../test/fakes";
import { renderWithProviders } from "../../../test/render";
import { setTokens } from "../../../shared/auth/tokens";
import { PatientRegistrationScreen } from "./PatientRegistrationScreen";

const CREATE_URL = "/api/v1/patients/";

interface RegistrationOptions {
  matches?: unknown[];
  permissions?: string[];
  create?: () => Response | Promise<Response>;
}

function renderRegistration(options: RegistrationOptions = {}): ReturnType<typeof vi.fn> {
  const { matches = [], permissions = ["patient:read", "patient:write"], create } = options;
  setTokens(tokenPair());
  const fetchFn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/auth/me")) return jsonResponse(user({ permissions }));
    if (url.includes("/api/v1/patients/search")) {
      return jsonResponse({ items: matches, total: matches.length, limit: 10, offset: 0 });
    }
    if (url.endsWith(CREATE_URL) && init?.method === "POST") {
      return create ? create() : jsonResponse(patientResponse());
    }
    throw new Error(`Unexpected URL ${url}`);
  });
  renderWithProviders({
    client: new ApiClient({ fetchFn }),
    path: "/patients/new",
    children: (
      <Routes>
        <Route path="/patients/new" element={<PatientRegistrationScreen />} />
        <Route path="/patients/:patientId" element={<p>Destination profile stub</p>} />
      </Routes>
    ),
  });
  return fetchFn;
}

async function fillValidForm(): Promise<void> {
  await userEvent.type(screen.getByLabelText(/Full name/), "Synthetic Patient");
  await userEvent.type(screen.getByLabelText(/Date of birth/), "1994-01-15");
  await userEvent.type(screen.getByLabelText(/^CNIC/), "1234512345671");
}

describe("REC-01 registration", () => {
  it("blocks a save with no identity details and shows a field error", async () => {
    renderRegistration();
    await screen.findByText(/Registering into your assigned branch/);
    await userEvent.click(screen.getByRole("button", { name: "Save patient and generate MRN" }));
    expect(await screen.findAllByText(/Enter the patient's full name/)).toHaveLength(1);
  });

  it("validates age, mobile and CNIC formats before contacting the API", async () => {
    renderRegistration();
    await screen.findByText(/Registering into your assigned branch/);
    await userEvent.type(screen.getByLabelText(/Full name/), "Synthetic Patient");
    await userEvent.type(screen.getByLabelText(/Mobile number/), "123");
    await userEvent.type(screen.getByLabelText(/^CNIC/), "123");
    await userEvent.click(screen.getByRole("button", { name: "Save patient and generate MRN" }));
    expect(await screen.findByText(/date of birth or an estimated age/)).toBeTruthy();
    expect(screen.getByText(/11 digits for a Pakistani mobile number/)).toBeTruthy();
    expect(screen.getByText(/13-digit CNIC/)).toBeTruthy();
  });

  it("requires the duplicate warning to be resolved before saving", async () => {
    const matches = [{
      id: "55555555-5555-5555-5555-555555555555", mrn: "HOSP-2026-000001",
      full_name: "Existing Patient", age: "34 years", gender: "F", father_name: null,
      mobile_last4: "9999", status: "ACTIVE", is_temporary: false,
    }];
    const fetchFn = renderRegistration({ matches });
    await screen.findByText(/Registering into your assigned branch/);
    await fillValidForm();
    await userEvent.click(screen.getByRole("button", { name: "Save patient and generate MRN" }));
    expect(await screen.findByText(/Possible duplicate/)).toBeTruthy();
    expect(screen.getByText(/Existing Patient/)).toBeTruthy();
    expect(screen.getByText(/••••9999/)).toBeTruthy();
    expect(fetchFn.mock.calls.some(([, init]) => (init as RequestInit | undefined)?.method === "POST")).toBe(false);

    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: "Save patient and generate MRN" }));
    expect(await screen.findByText("Destination profile stub")).toBeTruthy();
  });

  it("registers a patient without CNIC and opens the created profile", async () => {
    renderRegistration();
    await screen.findByText(/Registering into your assigned branch/);
    await userEvent.type(screen.getByLabelText(/Full name/), "Synthetic Patient");
    await userEvent.type(screen.getByLabelText(/Estimated age/), "34");
    await userEvent.click(screen.getByRole("button", { name: "Save patient and generate MRN" }));
    expect(await screen.findByText("Destination profile stub")).toBeTruthy();
  });

  it("reports a safe error when the API rejects a duplicate", async () => {
    renderRegistration({
      create: () => jsonResponse({ code: "CONFLICT", message: "Duplicate", correlation_id: "c" }, 409),
    });
    await screen.findByText(/Registering into your assigned branch/);
    await fillValidForm();
    await userEvent.click(screen.getByRole("button", { name: "Save patient and generate MRN" }));
    expect(await screen.findByText(/possible duplicate exists/)).toBeTruthy();
  });

  it("reports a network failure without claiming anything was saved", async () => {
    renderRegistration({ create: () => { throw new TypeError("offline"); } });
    await screen.findByText(/Registering into your assigned branch/);
    await userEvent.type(screen.getByLabelText(/Full name/), "Synthetic Patient");
    await userEvent.type(screen.getByLabelText(/Estimated age/), "34");
    await userEvent.click(screen.getByRole("button", { name: "Save patient and generate MRN" }));
    expect(await screen.findByText(/Nothing was saved/)).toBeTruthy();
  });

  it("reports a generic failure without leaking details", async () => {
    renderRegistration({
      create: () => jsonResponse({ code: "INTERNAL", message: "boom", correlation_id: "c" }, 500),
    });
    await screen.findByText(/Registering into your assigned branch/);
    await userEvent.type(screen.getByLabelText(/Full name/), "Synthetic Patient");
    await userEvent.type(screen.getByLabelText(/Estimated age/), "34");
    await userEvent.click(screen.getByRole("button", { name: "Save patient and generate MRN" }));
    expect(await screen.findByText(/Registration was not completed/)).toBeTruthy();
  });

  it("explains when the signed-in account has no branch assignment", async () => {
    // Could only happen with a misconfigured account; the screen refuses to guess.
    setTokens(tokenPair());
    const fetchFn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return jsonResponse(user({ branch_id: "", permissions: ["patient:read", "patient:write"] }));
      }
      if (url.includes("/api/v1/patients/search")) {
        return jsonResponse({ items: [], total: 0, limit: 10, offset: 0 });
      }
      if (url.endsWith(CREATE_URL) && init?.method === "POST") return jsonResponse(patientResponse());
      throw new Error(`Unexpected URL ${url}`);
    });
    renderWithProviders({
      client: new ApiClient({ fetchFn }),
      path: "/patients/new",
      children: <PatientRegistrationScreen />,
    });
    await screen.findByText(/Registering into your assigned branch/);
    await userEvent.type(screen.getByLabelText(/Full name/), "Synthetic Patient");
    await userEvent.type(screen.getByLabelText(/Estimated age/), "34");
    await userEvent.click(screen.getByRole("button", { name: "Save patient and generate MRN" }));
    expect(await screen.findByText(/not assigned to a branch/)).toBeTruthy();
  });
});
