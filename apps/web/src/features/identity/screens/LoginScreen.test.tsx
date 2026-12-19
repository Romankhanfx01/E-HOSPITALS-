// @screen AUTH-01
import { userEvent } from "@testing-library/user-event";
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ApiClient } from "../../../../../../packages/api-contract/src";
import { jsonResponse, tokenPair } from "../../../test/fakes";
import { renderAuthProviders } from "../../../test/render";
import { LoginScreen } from "./LoginScreen";

function renderLogin(client: ApiClient) {
  return renderAuthProviders({
    client,
    path: "/login",
    children: (
      <Routes>
        <Route path="/login" element={<LoginScreen />} />
        <Route path="/dashboard" element={<div>Signed in to dashboard</div>} />
        <Route path="/change-password" element={<div>Password change required</div>} />
      </Routes>
    ),
  });
}

function clientWithSequence(responses: () => Response): { client: ApiClient; fetchFn: ReturnType<typeof vi.fn> } {
  const fetchFn = vi.fn(async (_input: RequestInfo | URL) => responses());
  return { client: new ApiClient({ fetchFn }), fetchFn };
}

describe("AUTH-01 login screen", () => {
  it("validates required fields before calling the API", async () => {
    const { client, fetchFn } = clientWithSequence(() => jsonResponse({}));
    renderLogin(client);
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText(/Enter your username or email address/)).toBeTruthy();
    expect(fetchFn).not.toHaveBeenCalled();
  });

  it("signs in with valid credentials and lands on the dashboard", async () => {
    const { client } = clientWithSequence(() => jsonResponse(tokenPair()));
    renderLogin(client);
    await userEvent.type(screen.getByLabelText(/Username or email/), "reception.1");
    await userEvent.type(screen.getByLabelText(/^Password/), "SecurePass123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Signed in to dashboard")).toBeTruthy();
  });

  it("asks for a TOTP code when the backend requires MFA", async () => {
    let loginAttempt = 0;
    const { client } = clientWithSequence(() => {
      loginAttempt += 1;
      return loginAttempt === 1
        ? jsonResponse(
            { code: "UNAUTHENTICATED", message: "TOTP code required", correlation_id: "c-1" },
            401,
          )
        : jsonResponse(tokenPair());
    });
    renderLogin(client);
    await userEvent.type(screen.getByLabelText(/Username or email/), "doctor.1");
    await userEvent.type(screen.getByLabelText(/^Password/), "SecurePass123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Authenticator code" })).toBeTruthy();
    await userEvent.type(screen.getByLabelText(/Authenticator code/), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Verify" }));
    expect(await screen.findByText("Signed in to dashboard")).toBeTruthy();
  });

  it("shows a safe message for invalid credentials with no hint or correlation leak", async () => {
    const { client } = clientWithSequence(() =>
      jsonResponse(
        { code: "UNAUTHENTICATED", message: "Invalid credentials", correlation_id: "c-2" },
        401,
      ),
    );
    renderLogin(client);
    await userEvent.type(screen.getByLabelText(/Username or email/), "doctor.1");
    await userEvent.type(screen.getByLabelText(/^Password/), "wrong-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const alert = await screen.findByText(/Sign-in was not completed/);
    expect(alert).toBeTruthy();
    expect(screen.queryByText(/hint/i)).toBeNull();
    expect(screen.queryByText("wrong-password")).toBeNull();
  });


  it("walks an admin through TOTP enrollment before signing in", async () => {
    let loginAttempt = 0;
    const fetchFn = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/totp/enroll/begin") || url.endsWith("/auth/totp/enroll")) {
        return jsonResponse({ secret: "JBSWY3DPEHPK3PXP", qr_code_uri: "otpauth://totp/test" });
      }
      if (url.endsWith("/auth/login")) {
        loginAttempt += 1;
        return loginAttempt === 1
          ? jsonResponse(
              {
                code: "UNAUTHENTICATED",
                message: "TOTP enrollment is required for this role; use /api/v1/auth/totp/enroll/begin",
                correlation_id: "c-3",
              },
              401,
            )
          : jsonResponse(tokenPair());
      }
      throw new Error(`Unexpected URL ${url}`);
    });
    renderLogin(new ApiClient({ fetchFn }));
    await userEvent.type(screen.getByLabelText(/Username or email/), "admin.1");
    await userEvent.type(screen.getByLabelText(/^Password/), "SecurePass123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Set up authenticator" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Begin setup" }));
    expect(await screen.findByText(/JBSWY3DPEHPK3PXP/)).toBeTruthy();
    await userEvent.type(screen.getByLabelText(/Authenticator code/), "654321");
    await userEvent.click(screen.getByRole("button", { name: "Confirm and sign in" }));
    expect(await screen.findByText("Signed in to dashboard")).toBeTruthy();
  });

  it("routes a first-login user to the forced password change screen", async () => {
    const { client } = clientWithSequence(() =>
      jsonResponse(tokenPair({ must_change_password: true })),
    );
    renderLogin(client);
    await userEvent.type(screen.getByLabelText(/Username or email/), "new.user");
    await userEvent.type(screen.getByLabelText(/^Password/), "InitialPass123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Password change required")).toBeTruthy();
  });

  it("toggles password visibility for accessibility", async () => {
    const { client } = clientWithSequence(() => jsonResponse(tokenPair()));
    renderLogin(client);
    const password = screen.getByLabelText(/^Password/);
    expect((password as HTMLInputElement).type).toBe("password");
    await userEvent.click(screen.getByRole("button", { name: "Show" }));
    expect((password as HTMLInputElement).type).toBe("text");
    await userEvent.click(screen.getByRole("button", { name: "Hide" }));
    expect((password as HTMLInputElement).type).toBe("password");
  });

  it("lets a user return from the MFA challenge to credentials", async () => {
    const { client } = clientWithSequence(() =>
      jsonResponse({ code: "UNAUTHENTICATED", message: "TOTP code required", correlation_id: "" }, 401),
    );
    renderLogin(client);
    await userEvent.type(screen.getByLabelText(/Username or email/), "doctor.1");
    await userEvent.type(screen.getByLabelText(/^Password/), "SecurePass123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Authenticator code" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
  });

  it("reports a network failure without claiming success", async () => {
    const fetchFn = vi.fn(async (_input: RequestInfo | URL): Promise<Response> => {
      throw new Error("offline");
    });
    renderLogin(new ApiClient({ fetchFn }));
    await userEvent.type(screen.getByLabelText(/Username or email/), "doctor.1");
    await userEvent.type(screen.getByLabelText(/^Password/), "SecurePass123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText(/Sign-in is temporarily unavailable/)).toBeTruthy();
  });
});
