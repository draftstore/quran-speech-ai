import { test, expect } from "@playwright/test";

// Public & user routes (Admin routes intentionally excluded)
const USER_ROUTES = ["/", "/auth", "/studio", "/contact", "/profile"];

test.describe("QuranAI Full Responsive & Health Audit", () => {
  for (const route of USER_ROUTES) {
    test(`Page health, responsive overflow & images on ${route}`, async ({ page }) => {
      const consoleErrors: string[] = [];
      const pageErrors: string[] = [];

      page.on("console", (msg) => {
        if (msg.type() === "error") consoleErrors.push(msg.text());
      });
      page.on("pageerror", (err) => pageErrors.push(err.message));

      const response = await page.goto(route, { waitUntil: "networkidle" });
      expect(response?.status(), `HTTP status failed on ${route}`).toBeLessThan(400);

      // 1. Check horizontal overflow (Responsive check)
      const overflow = await page.evaluate(() => {
        return document.documentElement.scrollWidth - document.documentElement.clientWidth;
      });
      expect(overflow, `Horizontal overflow (${overflow}px) detected on ${route}`).toBeLessThanOrEqual(2);

      // 2. Check all visible images load properly
      const brokenImages = await page.evaluate(() => {
        return Array.from(document.querySelectorAll("img"))
          .filter((img) => img.offsetParent !== null)
          .filter((img) => !img.complete || img.naturalWidth === 0)
          .map((img) => img.getAttribute("src"));
      });
      expect(brokenImages, `Broken images on ${route}`).toEqual([]);

      // 3. No uncaught runtime errors
      expect(pageErrors, `Uncaught page errors on ${route}`).toEqual([]);
      expect(
        consoleErrors.filter((e) => !e.includes("Failed to fetch") && !e.includes("401")),
        `Console errors on ${route}`
      ).toEqual([]);
    });
  }
});

test.describe("Navigation & Clickability Regression", () => {
  test("Navbar logo returns to home & CTA navigates to /auth", async ({ page }) => {
    await page.goto("/contact", { waitUntil: "networkidle" });

    // Click primary CTA ("শুরু করুন")
    const cta = page.locator("header a, nav a").filter({ hasText: "শুরু করুন" }).first();
    if (await cta.isVisible()) {
      await cta.click();
      await expect(page).toHaveURL(/\/auth/);
    }

    // Click brand logo to go back Home
    const homeLogo = page.locator('header a[href="/"], nav a[href="/"]').first();
    await expect(homeLogo).toBeVisible();
    await homeLogo.click();
    await expect(page).toHaveURL(/\/$/);
  });
});

test.describe("Auth Page Dynamic Flow (3-Tab Signup, Forgot, Backup)", () => {
  test("All auth modes & 3 signup role tabs render and switch cleanly", async ({ page }) => {
    await page.goto("/auth", { waitUntil: "networkidle" });

    // Switch to Signup tab
    await page.getByRole("button", { name: "নতুন অ্যাকাউন্ট" }).click();

    // Tab 1: Individual Learner
    await page.getByRole("button", { name: "সাধারণ শিক্ষার্থী" }).click();
    await expect(page.locator("select").first()).toBeVisible();

    // Tab 2: Madrasa Student -> Madrasa Code field appears
    await page.getByRole("button", { name: "মাদ্রাসা শিক্ষার্থী" }).click();
    await expect(page.getByPlaceholder("মাদ্রাসার নাম বা EIIN লিখে খুঁজুন...")).toBeVisible();

    // Tab 3: Ustad -> Qualification field appears
    await page.getByRole("button", { name: "উস্তাদ / শিক্ষক" }).click();
    await expect(page.getByPlaceholder("হাফেজ / ক্বারী / আলেম")).toBeVisible();

    // Back to Login -> Forgot Password -> Backup Code
    await page.getByRole("button", { name: "লগইন করুন" }).first().click();
    await page.getByRole("button", { name: "পাসওয়ার্ড ভুলে গেছেন?" }).click();
    await expect(page.getByRole("button", { name: /রিসেট লিংক পাঠান/ })).toBeVisible();

    await page.getByRole("button", { name: /লগইনে ফিরে যান/ }).click();
    await page.getByRole("button", { name: /ব্যাকআপ কোড দিয়ে প্রবেশ/ }).click();
    await expect(page.getByPlaceholder("XXXX-XXXX")).toBeVisible();
  });
});