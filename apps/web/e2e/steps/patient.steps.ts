/** REC-01/REC-02 browser journeys with synthetic fixtures; no real patient data. */
import { expect, type Page } from "@playwright/test";
import { createBdd } from "playwright-bdd";

const { Given, When, Then } = createBdd();

let timelineEntries: {
  action: string;
  entity_type: string;
  occurred_at: string;
  reason: string | null;
}[] = [];

interface Match {
  id: string;
  mrn: string;
  full_name: string;
  age: string;
  gender: string;
  father_name: string | null;
  mobile_last4: string | null;
  status: string;
  is_temporary: boolean;
}

const EXISTING: Match = {
  id: "55555555-5555-5555-5555-555555555555",
  mrn: "HOSP-2026-000001",
  full_name: "Existing Synthetic Patient",
  age: "34 years",
  gender: "F",
  father_name: "Synthetic Father",
  mobile_last4: "9999",
  status: "ACTIVE",
  is_temporary: false,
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
  must_change_password: false,
  roles: ["receptionist"],
  permissions: ["patient:read", "patient:write"],
  departments: ["Reception"],
  last_login_at: null,
  created_at: "2026-01-01T00:00:00Z",
};

const TOKENS = {
  accessToken: "synthetic-e2e-access",
  refreshToken: "synthetic-e2e-refresh",
  sessionId: "22222222-2222-2222-2222-222222222222",
  accessExpiresAt: 1_900_000_000,
  refreshExpiresAt: 1_900_360_000,
};

const PATIENT = {
  ...EXISTING,
  branch_id: USER.branch_id,
  date_of_birth: "1992-01-15",
  estimated_age: null,
  cnic_last4: "6789",
  city: "Karachi",
  address: null,
  guardian_name: null,
  guardian_relation: null,
  consents: [],
  version: 1,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

let matches: Match[] = [];

function json(body: unknown, status = 200) {
  return { status, contentType: "application/json", body: JSON.stringify(body) };
}

async function stub(page: Page): Promise<void> {
  const currentMatches = matches;
  const currentTimelineEntries = timelineEntries;
  await page.addInitScript((tokens) => {
    window.sessionStorage.setItem("ehospital.session", JSON.stringify(tokens));
  }, TOKENS);
  await page.route("**/api/v1/auth/me", (route) => route.fulfill(json(USER)));
  await page.route(/\/api\/v1\/patients\/[0-9a-fA-F-]{36}\/break-glass$/, (route) =>
    route.fulfill(json({ granted_until: "18-Mar-2026 10:00", reason: "Emergency", audited: true })),
  );
  await page.route(/\/api\/v1\/patients\/[0-9a-fA-F-]{36}\/timeline$/, (route) =>
    route.fulfill(json({ patient_id: PATIENT.id, entries: currentTimelineEntries })),
  );
  await page.route(/\/api\/v1\/patients\/[0-9a-fA-F-]{36}$/, (route) =>
    route.fulfill(json(PATIENT)),
  );
  await page.route(/\/api\/v1\/patients\/search(\?.*)?$/, (route) =>
    route.fulfill(
      json({ items: currentMatches, total: currentMatches.length, limit: 10, offset: 0 }),
    ),
  );
  await page.route(/\/api\/v1\/patients\/?$/, (route) => {
    if (route.request().method() !== "POST") return route.fulfill(json(PATIENT));
    // Fake API mirrors registration -> audit -> timeline: the entry exists only
    // after the browser successfully submits the registration form.
    currentTimelineEntries.push({
      action: "patient:register",
      entity_type: "patient",
      occurred_at: "2026-03-18T10:00:00+05:00",
      reason: null,
    });
    return route.fulfill(json(PATIENT, 201));
  });
}

async function fillRegistration(page: Page, cnic: string): Promise<void> {
  await page.getByLabel(/Full name/).fill("New Synthetic Patient");
  await page.getByLabel(/Date of birth/).fill("1994-01-15");
  await page.getByLabel(/^CNIC/).fill(cnic);
}

Given("an existing patient with the same CNIC", async ({ page }) => {
  matches = [EXISTING];
  await stub(page);
  await page.goto("/patients");
});

Given("no duplicate match after search", async ({ page }) => {
  matches = [];
  await stub(page);
  await page.goto("/patients");
});

When("the receptionist opens the patient registry", async ({ page }) => {
  matches = [EXISTING];
  timelineEntries = [];
  await stub(page);
  await page.goto("/patients");
});

When("the receptionist searches and then starts a new registration", async ({ page }) => {
  await page.getByLabel(/Name, MRN or CNIC/).fill("1234512345671");
  await page.getByRole("button", { name: "Search patients" }).click();
  await expect(page.getByRole("link", { name: EXISTING.mrn })).toBeVisible();
  await page.getByRole("button", { name: "Register new patient" }).click();
  await expect(page).toHaveURL(/\/patients\/new/);
  await fillRegistration(page, "1234512345671");
  await page.getByRole("button", { name: "Save patient and generate MRN" }).click();
});

Then("potential matches are shown with minimum identifiers", async ({ page }) => {
  await expect(page.getByText(/Possible duplicate/)).toBeVisible();
  await expect(page.getByText(EXISTING.mrn)).toBeVisible();
  await expect(page.getByText(EXISTING.full_name)).toBeVisible();
  await expect(page.getByText("••••9999")).toBeVisible();
  await expect(page.getByText("1234512345671")).toHaveCount(0);
});

When("the receptionist confirms the possible match and saves", async ({ page }) => {
  const checkbox = page.getByRole("checkbox", { name: /checked the possible matches/i });
  await checkbox.check();
  await page.getByRole("button", { name: "Save patient and generate MRN" }).click();
  await expect(page).toHaveURL(/\/patients\//);
});

Then("the patient timeline is visible", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Patient timeline" })).toBeVisible();
  await expect(page.getByText("patient:register")).toBeVisible();
});

Then("the duplicate warning must be resolved before saving", async ({ page }) => {
  const checkbox = page.getByRole("checkbox", {
    name: /checked the possible matches/i,
  });
  await expect(checkbox).not.toBeChecked();
  await expect(page).toHaveURL(/\/patients\/new/);
});

When("the receptionist completes registration", async ({ page }) => {
  await page.getByRole("button", { name: "Register new patient" }).click();
  await fillRegistration(page, "9999922222222");
  await page.getByRole("button", { name: "Save patient and generate MRN" }).click();
  await expect(page).toHaveURL(/\/patients\/55555555-5555-5555-5555-555555555555/);
});

Then("the generated MRN is displayed", async ({ page }) => {
  await expect(page.getByRole("heading", { name: EXISTING.full_name })).toBeVisible();
  await expect(page.getByText(EXISTING.mrn).first()).toBeVisible();
  await expect(page.getByText("••••6789")).toBeVisible();
});

Then("a patient card with MRN barcode can be printed", async ({ page }) => {
  const card = page.getByRole("region", { name: "Patient card" });
  await expect(card).toBeVisible();
  await expect(page.getByRole("img", { name: `MRN barcode ${EXISTING.mrn}` })).toBeVisible();
  await expect(page.getByRole("button", { name: "Print patient card" })).toBeVisible();
});
