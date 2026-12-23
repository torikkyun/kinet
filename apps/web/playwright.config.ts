import { defineConfig, devices } from "@playwright/test"

// The flow runs against the prod stack (docker/compose.prod.yml + compose.e2e.yml).
// Caddy signs localhost with its internal CA, hence ignoreHTTPSErrors.
export default defineConfig({
  testDir: "./e2e",
  testMatch: "*.e2e.ts",
  // One serial flow on one stack: parallel workers would share the database.
  workers: 1,
  timeout: 180_000,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "https://localhost",
    ignoreHTTPSErrors: true,
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
})
