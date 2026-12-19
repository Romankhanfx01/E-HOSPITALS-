// @screen REC-01 — patient search states.
import { screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiClient } from "../../../../../../packages/api-contract/src";
import { jsonResponse, patientSummary, tokenPair, user } from "../../../test/fakes";
import { renderWithProviders } from "../../../test/render";
import { setTokens } from "../../../shared/auth/tokens";
import { PatientSearchScreen } from "./PatientSearchScreen";

function renderSearch(
  body: unknown,
  status = 200,
  permissions: string[] = ["patient:read", "patient:write"],
): void {
  setTokens(tokenPair());
  const fetchFn = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/auth/me")) return jsonResponse(user({ permissions }));
    if (url.includes("/api/v1/patients/search")) return jsonResponse(body, status);
    throw new Error(`Unexpected URL ${url}`);
  });
  renderWithProviders({
    client: new ApiClient({ fetchFn }), path: "/patients", children: <PatientSearchScreen />,
  });
}

describe("REC-01 patient search", () => {
  it("shows an honest empty state before a search", async () => {
    renderSearch({ items: [], total: 0, limit: 20, offset: 0 });
    expect(screen.getByText("No search yet")).toBeTruthy();
    expect(await screen.findByRole("button", { name: "Register new patient" })).toBeTruthy();
  });

  it("asks for at least three characters before searching", async () => {
    renderSearch({ items: [], total: 0, limit: 20, offset: 0 });
    await userEvent.type(screen.getByLabelText(/Name, MRN or CNIC/), "ab");
    await userEvent.click(screen.getByRole("button", { name: "Search patients" }));
    expect(await screen.findByText("Enter at least 3 characters.")).toBeTruthy();
  });

  it("shows only minimum identifiers in the result table", async () => {
    renderSearch({ items: [patientSummary()], total: 1, limit: 20, offset: 0 });
    await userEvent.type(screen.getByLabelText(/Name, MRN or CNIC/), "HOSP-2026-000001");
    await userEvent.click(screen.getByRole("button", { name: "Search patients" }));
    expect(await screen.findByRole("link", { name: "HOSP-2026-000001" })).toBeTruthy();
    expect(screen.getByText("Synthetic Patient")).toBeTruthy();
    expect(screen.getByText("••••1234")).toBeTruthy();
    expect(screen.queryByText(/6789/)).toBeNull();
  });

  it("shows an error state without inventing results", async () => {
    renderSearch({ code: "FORBIDDEN", message: "Forbidden", correlation_id: "c" }, 403);
    await userEvent.type(screen.getByLabelText(/Name, MRN or CNIC/), "Synthetic");
    await userEvent.click(screen.getByRole("button", { name: "Search patients" }));
    expect(await screen.findByText(/does not include access/)).toBeTruthy();
  });

  it("shows a generic safe message for server failures", async () => {
    renderSearch({ code: "INTERNAL", message: "boom", correlation_id: "c" }, 500);
    await userEvent.type(screen.getByLabelText(/Name, MRN or CNIC/), "Synthetic");
    await userEvent.click(screen.getByRole("button", { name: "Search patients" }));
    expect(await screen.findByText(/temporarily unavailable/)).toBeTruthy();
  });

  it("tells read-only staff to ask reception to register an unmatched patient", async () => {
    renderSearch({ items: [], total: 0, limit: 20, offset: 0 }, 200, ["patient:read"]);
    await userEvent.type(screen.getByLabelText(/Name, MRN or CNIC/), "Nobody");
    await userEvent.click(screen.getByRole("button", { name: "Search patients" }));
    expect(await screen.findByText(/Ask reception to register the patient/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Register new patient" })).toBeNull();
  });
});
