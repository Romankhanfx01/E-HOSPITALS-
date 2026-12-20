// @screen REC-01 — profile, consent and break-glass states.
import { screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ApiClient, type Schemas } from "../../../../../../packages/api-contract/src";
import { jsonResponse, patientResponse, tokenPair, user } from "../../../test/fakes";
import { setTokens } from "../../../shared/auth/tokens";
import { renderWithProviders } from "../../../test/render";
import { PatientProfileScreen } from "./PatientProfileScreen";

interface ProfileOptions {
  status?: number;
  permissions?: string[];
  patient?: Parameters<typeof patientResponse>[0];
  breakGlassStatus?: number;
  timelineStatus?: number;
  timelineEntries?: Schemas["TimelineEntryResponse"][];
}

function renderProfile(options: ProfileOptions = {}): void {
  const {
    status = 200,
    permissions = ["patient:read"],
    patient,
    breakGlassStatus = 200,
    timelineStatus = 200,
    timelineEntries = [],
  } = options;
  setTokens(tokenPair());
  const fetchFn = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/auth/me")) return jsonResponse(user({ permissions }));
    if (url.includes("/api/v1/patients/") && url.endsWith("/break-glass")) {
      return breakGlassStatus === 200
        ? jsonResponse({ granted_until: "18-Mar-2026 10:00", reason: "Emergency", audited: true })
        : jsonResponse({ code: "FORBIDDEN", message: "Forbidden", correlation_id: "c" }, breakGlassStatus);
    }
    if (url.includes("/timeline")) {
      if (timelineStatus !== 200) {
        return jsonResponse(
          { code: "INTERNAL", message: "refused", correlation_id: "c" },
          timelineStatus,
        );
      }
      return jsonResponse({
        patient_id: "55555555-5555-5555-5555-555555555555",
        entries: timelineEntries,
      });
    }
    if (url.includes("/api/v1/patients/")) {
      if (status === 200) return jsonResponse(patientResponse(patient));
      return jsonResponse(
        { code: status === 403 ? "FORBIDDEN" : "INTERNAL", message: "refused", correlation_id: "c" },
        status,
      );
    }
    throw new Error(`Unexpected URL ${url}`);
  });
  renderWithProviders({
    client: new ApiClient({ fetchFn }),
    path: "/patients/55555555-5555-5555-5555-555555555555",
    children: (
      <Routes>
        <Route path="/patients/:patientId" element={<PatientProfileScreen />} />
      </Routes>
    ),
  });
}

describe("REC-01 patient profile", () => {
  it("shows the MRN and masks the CNIC", async () => {
    renderProfile();
    expect((await screen.findAllByText("HOSP-2026-000001")).length).toBeGreaterThan(0);
    expect(screen.getByText("••••6789")).toBeTruthy();
    expect(screen.queryByText(/1234512345671/)).toBeNull();
  });

  it("explains a permission denial without leaking record data", async () => {
    renderProfile({ status: 403 });
    expect(await screen.findByText(/outside your care relationship/)).toBeTruthy();
  });

  it("shows a safe message when the record cannot be loaded", async () => {
    renderProfile({ status: 500 });
    expect(await screen.findByText(/could not be loaded/)).toBeTruthy();
  });

  it("records a reason for break-glass access", async () => {
    renderProfile({ permissions: ["patient:read", "patient:break_glass"] });
    await screen.findByRole("heading", { name: "Reasoned emergency access" });
    await userEvent.type(screen.getByLabelText(/Clinical reason/), "Emergency treatment required");
    await userEvent.click(screen.getByRole("button", { name: "Open limited access window" }));
    expect(await screen.findByText(/queued for review/)).toBeTruthy();
  });

  it("reports a refused break-glass request without claiming access", async () => {
    renderProfile({ permissions: ["patient:read", "patient:break_glass"], breakGlassStatus: 403 });
    await screen.findByRole("heading", { name: "Reasoned emergency access" });
    await userEvent.type(screen.getByLabelText(/Clinical reason/), "Emergency treatment required");
    await userEvent.click(screen.getByRole("button", { name: "Open limited access window" }));
    expect(await screen.findByText(/Access was not granted/)).toBeTruthy();
  });

  it("renders the empty patient timeline state", async () => {
    renderProfile();
    expect(await screen.findByRole("heading", { name: "Patient timeline" })).toBeTruthy();
    expect(await screen.findByText("No timeline events")).toBeTruthy();
  });
  it("renders populated patient timeline entries", async () => {
    renderProfile({
      timelineEntries: [
        {
          action: "patient:register",
          entity_type: "patient",
          entity_id: "55555555-5555-5555-5555-555555555555",
          actor_user_id: "11111111-1111-1111-1111-111111111111",
          correlation_id: "corr-1",
          occurred_at: "2026-03-18T10:00:00+05:00",
          reason: "Registered at reception",
        },
      ],
    });
    await screen.findByRole("heading", { name: "Patient timeline" });
    expect(await screen.findByText("patient:register")).toBeTruthy();
    expect(screen.getByText(/Registered at reception/)).toBeTruthy();
  });
  it("shows a safe timeline error state", async () => {
    renderProfile({ timelineStatus: 500 });
    await screen.findByRole("heading", { name: "Patient timeline" });
    expect(await screen.findByText("Timeline unavailable")).toBeTruthy();
    expect(screen.getByText(/timeline could not be loaded/i)).toBeTruthy();
  });

  it("renders consent flags and safe placeholders for missing identity fields", async () => {
    renderProfile({
      patient: {
        is_temporary: true,
        status: "TEMPORARY",
        cnic_last4: null,
        date_of_birth: null,
        estimated_age: null,
        father_name: null,
        city: null,
        guardian_name: null,
        consents: [
          { treatment: true, sms: false, whatsapp: false, data_sharing: false, recorded_on: "01-Jan-2026", captured_by: "u1" },
          { treatment: false, sms: true, whatsapp: false, data_sharing: false, recorded_on: "02-Jan-2026", captured_by: "u1" },
          { treatment: false, sms: false, whatsapp: true, data_sharing: false, recorded_on: "03-Jan-2026", captured_by: "u1" },
          { treatment: false, sms: false, whatsapp: false, data_sharing: true, recorded_on: "04-Jan-2026", captured_by: "u1" },
        ],
      },
    });
    expect(await screen.findByText("Temporary identity")).toBeTruthy();
    expect(screen.getAllByText("Not recorded").length).toBeGreaterThanOrEqual(3);
    expect(screen.getByText("—")).toBeTruthy();
    expect(screen.getByText(/Treatment/)).toBeTruthy();
    expect(screen.getByText(/SMS/)).toBeTruthy();
    expect(screen.getByText(/WhatsApp/)).toBeTruthy();
    expect(screen.getByText(/Data sharing/)).toBeTruthy();
  });
});
