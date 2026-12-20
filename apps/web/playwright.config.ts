import { defineConfig, devices } from "@playwright/test";
import { defineBddConfig } from "playwright-bdd";

/** Gherkin scenarios in e2e/features drive the real UI; steps live in e2e/steps. */
const testDir = defineBddConfig({
  features: "e2e/features/**/*.feature",
  steps: "e2e/steps/**/*.ts",
  outputDir: ".bdd/tests",
});

export default defineConfig({
  testDir,
  // Keep browser evidence deterministic and avoid fixture cross-talk between BDD scenarios.
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: { baseURL: "http://localhost:5173", trace: "on-first-retry" },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        // CI installs the pinned revision; local machines can point at an
        // already-installed Chromium via E2E_CHROMIUM_PATH.
        launchOptions: process.env.E2E_CHROMIUM_PATH
          ? { executablePath: process.env.E2E_CHROMIUM_PATH }
          : {},
      },
    },
  ],
  webServer: {
    command: "pnpm dev",
    url: "http://localhost:5173",
    reuseExistingServer: !process.env.CI,
  },
});
