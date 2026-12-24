/**
 * AUTH-01 browser journey. Responses are synthetic fixtures served by the
 * browser itself; API behaviour is proven separately by pytest integration tests
 * against real PostgreSQL. No real patient or staff data is used.
 */
import { expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { createBdd } from "playwright-bdd";

const { Given, When, Then } = createBdd();

const TOKENS = {
  access_token: "synthetic-e2e-access",
  refresh_token: "synthetic-e2e-refresh",
  access_expires_at: 1_900_000_000,
  refresh_expires_at: 1_900_360_000,
  session_id: "22222222-2222-2222-2222-222222222222",
  token_type: "Bearer",
  must_change_password: false,
  warnings: [],
};

const USER = {
  id: "11111111-1111-1111-1111-111111111111",
  username: "reception.e2e",
  email: "reception.e2e@hospital.pk",
  full_name: "Synthetic Receptionist",
  status: "ACTIVE",
  hospital_id: "33333333-3333-3333-3333-333333333333",
  branch_id: "44444444-4444-4444-4444-444444444444",
  has_totp: false,
  roles: ["receptionist"],
  permissions: ["patient:read", "reception:appointment_manage"],
  departments: ["Reception"],
  last_login_at: null,
  created_at: "2026-01-01T00:00:00Z",
};

function stubSession(page: import("@playwright/test").Page, locked: boolean): void {
  void page.route("**/api/v1/auth/login", async (route) => {
    await route.fulfill(
      locked
        ? {
            status: 401,
            contentType: "application/json",
            body: JSON.stringify({
              code: "UNAUTHENTICATED",
              message: "Invalid credentials",
              correlation_id: "e2e-correlation",
            }),
          }
        : { status: 200, contentType: "application/json", body: JSON.stringify(TOKENS) },
    );
  });
  void page.route("**/api/v1/auth/me", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(USER) });
  });
}

Given("a staff user with valid credentials", async ({ page }) => {
  stubSession(page, false);
  await page.goto("/login");
});

Given("an account locked after five failed logins", async ({ page }) => {
  stubSession(page, true);
  await page.goto("/login");
});

When("the user logs in through the login screen", async ({ page }) => {
  await page.getByLabel(/Username or email/).fill("reception.e2e");
  await page.getByLabel(/^Password/).fill("SyntheticPass123");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
});

When("the user tries to log in again", async ({ page }) => {
  await page.getByLabel(/Username or email/).fill("locked.e2e");
  await page.getByLabel(/^Password/).fill("SyntheticPass123");
  await page.getByRole("button", { name: "Sign in" }).click();
});

Then("the application shell shows only modules permitted to that role", async ({ page }) => {
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await expect(nav.getByRole("link", { name: "Patient registry" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Administration" })).toHaveCount(0);
  const axeOptions = { page: page as unknown as ConstructorParameters<typeof AxeBuilder>[0]["page"] };
  const results = await new AxeBuilder(axeOptions).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations).toEqual([]);
});

Then("the user, role and department are visible in the top bar", async ({ page }) => {
  await expect(page.getByText("Synthetic Receptionist")).toBeVisible();
  await expect(page.getByText(/receptionist/).first()).toBeVisible();
  await expect(page.getByText(/Reception/).first()).toBeVisible();
});

Then("a plain-language lockout message is shown", async ({ page }) => {
  await expect(page.getByText(/Sign-in not completed/)).toBeVisible();
});

Then("no password hint is displayed", async ({ page }) => {
  await expect(page.getByText(/hint/i)).toHaveCount(0);
});
