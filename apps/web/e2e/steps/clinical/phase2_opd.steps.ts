/**
 * Phase 2 OPD browser journeys for REC-04, OPD-01 and OPD-02. The app talks to
 * the real API; the API is backed by the synthetic PostgreSQL test database.
 * All steps are consolidated here to avoid duplicate definitions across files.
 */
import { expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { createBdd } from "playwright-bdd";

const { Given, When, Then } = createBdd();

const VALID_PATIENT_ID = "aaaaaaaa-0000-4000-8000-000000000001";
const INVALID_PATIENT_ID = "not-a-uuid";
const VALID_VISIT_ID = "bbbbbbbb-0000-4000-8000-000000000001";
const INVALID_CONSULTATION_ID = "not-a-uuid";

async function signIn(page: import("@playwright/test").Page, username: string): Promise<void> {
  await page.waitForURL(/\/login/, { timeout: 10000 });
  await expect(page.getByLabel(/Username or email/)).toBeVisible({ timeout: 10000 });
  await page.getByLabel(/Username or email/).fill(username);
  await page.getByLabel(/^Password/).fill("DemoPass123!");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/, { timeout: 10000 });
}

Given("a real reception user with valid credentials", async ({ page }) => {
  await page.goto("/login");
  await signIn(page, "demo.reception");
});

Given("a real doctor user with valid credentials", async ({ page }) => {
  await page.goto("/login");
  await signIn(page, "demo.doctor");
});

When("the user opens the visit check-in screen", async ({ page }) => {
  await page.goto("/visits/new");
  await page.waitForLoadState("networkidle", { timeout: 10000 });
});

When("the user enters a non-uuid patient id", async ({ page }) => {
  await page.getByLabel(/Patient id/i).fill(INVALID_PATIENT_ID);
  await page.getByLabel("Visit number").fill("V-2026-0001");
});

When("the user submits the check-in", async ({ page }) => {
  await page.getByRole("button", { name: "Check in" }).click();
});

When("the user opens the consultation screen for a valid visit", async ({ page }) => {
  await page.goto(`/visits/${VALID_VISIT_ID}/consultations/new`);
});

When("the user opens the consultation screen without a draft", async ({ page }) => {
  await page.goto("/consultations/new");
});

When("the user opens the prescription screen for a valid consultation", async ({ page }) => {
  await page.goto("/consultations/cccccccccccccccc-0000-4000-8000-000000000001/prescriptions/new");
});

When("the user opens the prescription screen with invalid ids", async ({ page }) => {
  await page.goto(`/consultations/${INVALID_CONSULTATION_ID}/prescriptions/new`);
});

Then("the check-in form shows patient context and visit details", async ({ page }) => {
  await page.waitForURL(/\/visits\/new/, { timeout: 10000 });
  await page.waitForLoadState("networkidle", { timeout: 10000 });
  // Wait for auth session to restore (loading spinner to clear)
  await expect(page.locator(".ui-loading")).toBeHidden({ timeout: 15000 });
  await expect(page.getByRole("heading", { name: "Visit check-in" }).first()).toBeVisible({ timeout: 15000 });
  await expect(page.getByLabel("Visit number")).toBeVisible({ timeout: 15000 });
});

Then("the screen shows a validation error", async ({ page }) => {
  await expect(page.getByText(/valid patient|valid consultation|Open this screen from a consultation/i).first()).toBeVisible();
});

Then("no visit is created", async ({ page }) => {
  await expect(page.getByText("Checked in")).toHaveCount(0);
});

Then("no prescription is created", async ({ page }) => {
  await expect(page.getByText("Prescription finalized")).toHaveCount(0);
});

Then("the consultation draft form shows the visit context", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Consultation" }).first()).toBeVisible();
  await expect(page.getByLabel(/Doctor \(prescriber\) id/)).toBeVisible();
});

Then("the create action is disabled until a draft exists", async ({ page }) => {
  await expect(page.getByRole("button", { name: "Create consultation" })).toBeDisabled();
});

Then("the prescription composer shows the consultation context", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Prescription" }).first()).toBeVisible();
  await expect(page.getByLabel("Patient id")).toBeVisible();
});

Then("the form is accessible", async ({ page }) => {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations).toEqual([]);
});