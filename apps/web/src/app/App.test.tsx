// @screen AUTH-01 / DASH-01 — guard, role-filtered shell and permission gate.
import { screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiClient } from "../../../../packages/api-contract/src";
import { AppRoutes } from "./AppRoutes";
import { PatientBanner } from "./AppShell";
import { jsonResponse, tokenPair, user } from "../test/fakes";
import { renderWithProviders } from "../test/render";
import { setTokens, clearTokens } from "../shared/auth/tokens";

function clientFor(currentUser: ReturnType<typeof user>) {
  const fetchFn = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/auth/me")) return jsonResponse(currentUser);
    if (url.endsWith("/auth/logout")) return jsonResponse({ message: "Signed out" });
    if (url.includes("/api/v1/patients/search")) {
      return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
    }
    throw new Error(`Unexpected URL ${url}`);
  });
  return new ApiClient({ fetchFn });
}

describe("application shell", () => {
  it("redirects an unauthenticated visitor to the login screen", async () => {
    clearTokens();
    renderWithProviders({ client: clientFor(user()), path: "/dashboard", children: <AppRoutes /> });
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
  });

  it("shows only permitted modules and the user, role and department in the top bar", async () => {
    setTokens(tokenPair());
    const client = clientFor(user({ permissions: ["patient:read"], departments: ["Reception"] }));
    renderWithProviders({ client, path: "/dashboard", children: <AppRoutes /> });
    const nav = await screen.findByRole("navigation", { name: "Main navigation" });
    expect(within(nav).getByRole("link", { name: "Patient registry" })).toBeTruthy();
    expect(within(nav).queryByRole("link", { name: "Administration" })).toBeNull();
    expect(within(nav).queryByRole("link", { name: "Users & roles" })).toBeNull();
    expect(screen.getByText("Synthetic Receptionist")).toBeTruthy();
    expect(screen.getAllByText(/receptionist/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Reception/).length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "Worklist" })).toBeTruthy();
  });

  it("blocks the shell until the initial password is changed", async () => {
    setTokens(tokenPair());
    const client = clientFor(user({ must_change_password: true }));
    renderWithProviders({ client, path: "/dashboard", children: <AppRoutes /> });
    expect(await screen.findByRole("heading", { name: "Change your password" })).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "Main navigation" })).toBeNull();
  });

  it("denies a direct URL even when the link is hidden", async () => {
    setTokens(tokenPair());
    const client = clientFor(user({ permissions: [] }));
    renderWithProviders({ client, path: "/patients", children: <AppRoutes /> });
    expect(await screen.findByText("You do not have access to this area")).toBeTruthy();
  });

  it("signs out and returns to the login screen", async () => {
    setTokens(tokenPair());
    renderWithProviders({
      client: clientFor(user()),
      path: "/dashboard",
      children: <AppRoutes />,
    });
    const shell = await screen.findByRole("navigation", { name: "Main navigation" });
    expect(shell).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
  });

  it("applies a chosen theme and routes the global patient search", async () => {
    setTokens(tokenPair());
    renderWithProviders({
      client: clientFor(user({ permissions: ["patient:read"] })),
      path: "/dashboard",
      children: <AppRoutes />,
    });
    await screen.findByRole("navigation", { name: "Main navigation" });
    await userEvent.click(screen.getByRole("button", { name: "Dark theme" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    const search = screen.getByRole("searchbox", { name: "Global patient search" });
    await userEvent.type(search, "HOSP-2026-000001{enter}");
    expect(await screen.findByRole("heading", { name: "Find a patient" })).toBeTruthy();
  });

  it("shows an honest empty dashboard when no work areas are granted", async () => {
    setTokens(tokenPair());
    renderWithProviders({
      client: clientFor(user({ permissions: [] })),
      path: "/dashboard",
      children: <AppRoutes />,
    });
    expect(await screen.findByText("No work areas assigned")).toBeTruthy();
  });

  it("opens the patient registry with its patient banner", async () => {
    setTokens(tokenPair());
    renderWithProviders({
      client: clientFor(user({ permissions: ["patient:read"] })),
      path: "/patients",
      children: <AppRoutes />,
    });
    expect(await screen.findByRole("heading", { name: "Find a patient" })).toBeTruthy();
    expect(screen.getByText("No patient in context")).toBeTruthy();
  });

  it("ignores global search when the user has no patient permission", async () => {
    setTokens(tokenPair());
    renderWithProviders({
      client: clientFor(user({ permissions: [] })),
      path: "/dashboard",
      children: <AppRoutes />,
    });
    await screen.findByRole("searchbox", { name: "Global patient search" });
    await userEvent.type(screen.getByRole("searchbox", { name: "Global patient search" }), "MRN{enter}");
    expect(screen.getByRole("heading", { name: "Worklist" })).toBeTruthy();
  });

  it("renders the patient identity banner with minimum necessary data", () => {
    renderWithProviders({
      client: clientFor(user()),
      children: (
        <PatientBanner
          patient={{ mrn: "HOSP-2026-000001", name: "Synthetic Patient", age: "32", sex: "F", alerts: ["Penicillin"] }}
        />
      ),
    });
    expect(screen.getByLabelText("Patient identity")).toBeTruthy();
    expect(screen.getByText("HOSP-2026-000001")).toBeTruthy();
    expect(screen.getByText("Penicillin")).toBeTruthy();
  });

  it("uses safe fallbacks for a user with no role, department or known route", async () => {
    setTokens(tokenPair());
    renderWithProviders({
      client: clientFor(user({ roles: [], departments: [] })),
      path: "/unknown",
      children: <AppRoutes />,
    });
    expect(await screen.findByText(/E-HOSPITAL \/ Workspace/)).toBeTruthy();
    expect(screen.getAllByText("No role").length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "Workspace" })).toBeTruthy();
  });

  it("follows the OS preference when system theme is selected", async () => {
    setTokens(tokenPair());
    const original = window.matchMedia;
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: true,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));
    try {
      renderWithProviders({
        client: clientFor(user()),
        path: "/dashboard",
        children: <AppRoutes />,
      });
      await screen.findByRole("navigation", { name: "Main navigation" });
      await userEvent.click(screen.getByRole("button", { name: "System theme" }));
      expect(document.documentElement.dataset.theme).toBe("dark");
    } finally {
      window.matchMedia = original;
    }
  });

  it("shows that no safety alert is recorded when the patient has none", () => {
    renderWithProviders({
      client: clientFor(user()),
      children: (
        <PatientBanner patient={{ mrn: "MRN-1", name: "Synthetic", age: "30", sex: "M" }} />
      ),
    });
    expect(screen.getByText("None recorded")).toBeTruthy();
  });

  it("offers only the organization work area to an admin without patient access", async () => {
    setTokens(tokenPair());
    renderWithProviders({
      client: clientFor(user({ permissions: ["organization:read"] })),
      path: "/dashboard",
      children: <AppRoutes />,
    });
    expect(await screen.findByText("Organization setup")).toBeTruthy();
    expect(screen.queryByText("Assigned work queue")).toBeNull();
  });
});
