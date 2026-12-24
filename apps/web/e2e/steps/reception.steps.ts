import { expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { createBdd } from "playwright-bdd";

const { When, Then } = createBdd();
const EXPECTED_BRANCH_ID = "44444444-4444-4444-4444-444444444444";

When("the user opens the appointment calendar", async ({ page }) => {
  await page.getByLabel(/Username or email/).fill("reception.e2e");
  await page.getByLabel(/^Password/).fill("SyntheticPass123");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  await page.goto("/appointments");
});

Then("the calendar shows the selected branch context", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Appointment calendar" }).first()).toBeVisible();
  await expect(page.getByText(EXPECTED_BRANCH_ID, { exact: true })).toBeVisible();
});

Then("appointment filters are available", async ({ page }) => {
  await expect(page.getByRole("form", { name: "Appointment filters" })).toBeVisible();
  await expect(page.getByLabel("Date")).toBeVisible();
  await expect(page.getByLabel("Doctor")).toBeVisible();

  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations).toEqual([]);
});
