import { defineConfig, devices } from "@playwright/test";

// Chat page tests. A throwaway Supabase user logs in for real (global setup); the GovernedDesk API is
// never called: NEXT_PUBLIC_API_URL points at a port nothing listens on and each test mocks it.
// Needs ../.env.test (same file as `npm run test:rls`) and web/.env.local. No model cost.
export const PORT = 3100;
export const FAKE_API = "http://127.0.0.1:59999";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1, // one throwaway user, one browser tab history; also light on the laptop
  retries: 0,
  reporter: [["list"], ["json", { outputFile: "e2e/.results/report.json" }]],
  globalSetup: "./e2e/global-setup.ts",
  globalTeardown: "./e2e/global-teardown.ts",
  use: {
    baseURL: `http://localhost:${PORT}`,
    storageState: "e2e/.auth/state.json",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npx next dev -p ${PORT}`,
    url: `http://localhost:${PORT}/auth/login`,
    reuseExistingServer: false, // a server started elsewhere could point at the real API
    timeout: 180_000,
    env: { NEXT_PUBLIC_API_URL: FAKE_API },
  },
});
