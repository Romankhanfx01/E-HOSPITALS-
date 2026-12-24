import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ApiClient } from "../../../../../../packages/api-contract/src";
import { AppointmentCalendarScreen } from "./AppointmentCalendarScreen";
import { renderWithProviders } from "../../../test/render";
import { jsonResponse, tokenPair, user } from "../../../test/fakes";
import { setTokens } from "../../../shared/auth/tokens";

function clientFor(currentUser: ReturnType<typeof user>, appointments = { items: [], total: 0, from_at: null, to_at: null }): ApiClient {
  return new ApiClient({
    fetchFn: async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return jsonResponse(currentUser);
      if (url.includes("/reception/appointments")) return jsonResponse(appointments);
      throw new Error(`Unexpected URL ${url}`);
    },
  });
}

describe("appointment calendar", () => {
  it("shows branch context and preserves URL filters from the server", async () => {
    setTokens(tokenPair());
    renderWithProviders({
      client: clientFor(user({ permissions: ["reception:appointment_manage"], branch_id: "branch-7" })),
      path: "/appointments?date=2026-01-15&doctor=Dr%20Ali",
      children: <AppointmentCalendarScreen />,
    });

    expect(await screen.findByRole("heading", { name: "Appointment calendar" })).toBeTruthy();
    expect(screen.getByText(/Branch context:/)).toBeTruthy();
    expect(screen.getByDisplayValue("2026-01-15")).toBeTruthy();
    expect(screen.getByDisplayValue("Dr Ali")).toBeTruthy();
    await waitFor(() => expect(screen.getByText(/No appointments found/i)).toBeTruthy());
  });

  it("explains the permission state", async () => {
    setTokens(tokenPair());
    renderWithProviders({
      client: clientFor(user({ permissions: [] })),
      children: <AppointmentCalendarScreen />,
    });

    expect(await screen.findByText(/do not have appointment management permission/i)).toBeTruthy();
  });
});
