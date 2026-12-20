import { defineConfig } from "@playwright/test";

const BASE_URL = process.env.BASE_URL || "http://localhost:3000";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: 2,
  reporter: [
    ["list"],
    ["html", { outputFolder: "playwright-report", open: "never" }],
    ["json", { outputFile: "playwright-report/results.json" }],
  ],
  use: {
    baseURL: BASE_URL,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "Mobile (390px)", use: { viewport: { width: 390, height: 844 }, isMobile: true } },
    { name: "Tablet (820px)", use: { viewport: { width: 820, height: 1180 } } },
    { name: "Laptop (1280px)", use: { viewport: { width: 1280, height: 800 } } },
    { name: "Desktop (1440px)", use: { viewport: { width: 1440, height: 900 } } },
  ],
});