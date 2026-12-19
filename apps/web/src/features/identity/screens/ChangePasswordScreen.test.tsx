// @screen AUTH-01 — forced password change.
import { screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ApiClient } from "../../../../../../packages/api-contract/src";
import { jsonResponse, tokenPair, user } from "../../../test/fakes";
import { renderAuthProviders } from "../../../test/render";
import { setTokens } from "../../../shared/auth/tokens";
import { ChangePasswordScreen } from "./ChangePasswordScreen";

function renderChangePassword(status = 200) {
  setTokens(tokenPair());
  const fetchFn = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/auth/me")) return jsonResponse(user());
    if (url.endsWith("/auth/change-password")) {
      return status === 200
        ? jsonResponse({ message: "Password changed" })
        : jsonResponse({ code: "UNAUTHENTICATED", message: "Invalid credentials", correlation_id: "c" }, status);
    }
    throw new Error(`Unexpected URL ${url}`);
  });
  renderAuthProviders({
    client: new ApiClient({ fetchFn }),
    path: "/change-password",
    children: (
      <Routes>
        <Route path="/change-password" element={<ChangePasswordScreen />} />
        <Route path="/dashboard" element={<div>Dashboard after change</div>} />
      </Routes>
    ),
  });
  return fetchFn;
}

describe("forced password change", () => {
  it("rejects a mismatched confirmation without calling the API", async () => {
    const fetchFn = renderChangePassword();
    await userEvent.type(screen.getByLabelText(/Current password/), "InitialPass123");
    await userEvent.type(screen.getByLabelText(/^New password/), "NewSecurePass123");
    await userEvent.type(screen.getByLabelText(/Confirm new password/), "Different123");
    await userEvent.click(screen.getByRole("button", { name: "Save new password" }));
    expect(await screen.findByText(/do not match/)).toBeTruthy();
    expect(fetchFn).not.toHaveBeenCalledWith(expect.stringContaining("/change-password"), expect.anything());
  });

  it("saves the new password and returns to the dashboard", async () => {
    renderChangePassword();
    await userEvent.type(screen.getByLabelText(/Current password/), "InitialPass123");
    await userEvent.type(screen.getByLabelText(/^New password/), "NewSecurePass123");
    await userEvent.type(screen.getByLabelText(/Confirm new password/), "NewSecurePass123");
    await userEvent.click(screen.getByRole("button", { name: "Save new password" }));
    expect(await screen.findByText("Dashboard after change")).toBeTruthy();
  });

  it("shows a safe error when the current password is rejected", async () => {
    renderChangePassword(401);
    await userEvent.type(screen.getByLabelText(/Current password/), "WrongPass123");
    await userEvent.type(screen.getByLabelText(/^New password/), "NewSecurePass123");
    await userEvent.type(screen.getByLabelText(/Confirm new password/), "NewSecurePass123");
    await userEvent.click(screen.getByRole("button", { name: "Save new password" }));
    expect(await screen.findByText(/Password not changed/)).toBeTruthy();
  });
});
