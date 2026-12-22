import { defineConfig, devices } from "@playwright/test";

const desktop = devices["Desktop Chrome"];

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  workers: process.env.CI ? 4 : 3,
  // Some tests wait for a simulated rip, which takes longer on a busy computer.
  timeout: 60_000,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: desktop },
    {
      name: "phone, dark",
      use: { ...desktop, viewport: { width: 320, height: 640 }, colorScheme: "dark" },
    },
  ],
});
