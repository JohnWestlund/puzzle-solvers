// Pictures for docs/WEB.md, taken at phone and desktop width.
//
// This uses the plain test, not the one in helpers.mjs that fails on console
// errors: in WebKit every screenshot logs one, because Playwright adds a style
// of its own that the page's content policy refuses. page.spec.mjs does the
// strict check in every browser.
import { expect, test } from "playwright/test";
import { open, paste, solve } from "./helpers.mjs";

const folder = "../../docs/screenshots";
const still = { animations: "disabled" };        // never mid-shake or mid-glow

test("screenshots", async ({ page }, info) => {
  const which = { chromium: "desktop", "phone-webkit": "phone" }[info.project.name];
  test.skip(!which, "one desktop browser and one phone");
  await open(page);
  await page.selectOption("#example", { label: "7 × 7 with walls" });
  await page.click("#load-example");
  await solve(page);
  await expect(page.locator("#engine")).toContainText("works offline");
  await page.screenshot({ ...still, path: `${folder}/${which}-numberlink.png`, fullPage: true });
  await page.check('input[name="type"][value="tiling"]');
  await page.selectOption("#example", { label: "Tetrominoes around holes" });
  await page.click("#load-example");
  await solve(page);
  await page.screenshot({ ...still, path: `${folder}/${which}-tiling.png`, fullPage: true });
  await page.getByRole("button", { name: "Edit shape of piece a" }).click();
  await page.locator("#tools-tiling").screenshot({ ...still, path: `${folder}/${which}-pieces.png` });
  await page.check('input[name="type"][value="starbattle"]');
  await page.selectOption("#example", { label: "10 × 10, two stars" });
  await page.click("#load-example");
  await solve(page);
  await page.screenshot({ ...still, path: `${folder}/${which}-starbattle.png`, fullPage: true });
  await page.check('input[name="type"][value="numberlink"]');
  await paste(page, "A,3,B.5.A,3,B");
  await solve(page);
  await page.screenshot({ ...still, path: `${folder}/${which}-no-solution.png`, fullPage: true });
});
