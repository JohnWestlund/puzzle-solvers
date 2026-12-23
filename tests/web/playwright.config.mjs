// Browser tests of the built page. First:  python tools/build_web.py
import { defineConfig, devices } from "playwright/test";

export default defineConfig({
  testDir: ".",
  testMatch: "*.spec.mjs",
  timeout: 180_000,
  expect: { timeout: 60_000 },
  workers: 1,
  reporter: "line",
  // served from a folder below the root, as it might be on a real site
  use: { baseURL: "http://127.0.0.1:8766/web/", trace: "off" },
  webServer: {
    command: "python3 -m http.server 8766 --bind 127.0.0.1 -d ../../dist",
    url: "http://127.0.0.1:8766/web/",
    reuseExistingServer: false,
    stdout: "ignore",
    stderr: "ignore",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "firefox", use: { ...devices["Desktop Firefox"] } },
    { name: "webkit", use: { ...devices["Desktop Safari"] } },
    { name: "phone-webkit", use: { ...devices["iPhone 13"] }, testMatch: ["page.spec.mjs", "juice.spec.mjs", "screenshots.spec.mjs"] },
    { name: "phone-chromium", use: { ...devices["Pixel 7"] }, testMatch: ["page.spec.mjs", "juice.spec.mjs"] },
  ],
});
