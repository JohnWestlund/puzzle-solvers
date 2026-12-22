// Pictures for docs/WEB.md, taken at phone and desktop width.
import { expect, open, paste, solve, test } from "./helpers.mjs";

const folder = "../../docs/screenshots";

test("screenshots", async ({ page }, info) => {
  const which = { chromium: "desktop", "phone-webkit": "phone" }[info.project.name];
  test.skip(!which, "one desktop browser and one phone");
  await open(page);
  await page.selectOption("#example", { label: "7 × 7 with walls" });
  await page.click("#load-example");
  await solve(page);
  await expect(page.locator("#engine")).toContainText("works offline");
  await page.screenshot({ path: `${folder}/${which}-numberlink.png`, fullPage: true });
  await page.check('input[name="type"][value="tiling"]');
  await page.selectOption("#example", { label: "Tetrominoes around holes" });
  await page.click("#load-example");
  await solve(page);
  await page.screenshot({ path: `${folder}/${which}-tiling.png`, fullPage: true });
  await paste(page, "A,3,B.5.A,3,B");
  await solve(page);
  await page.screenshot({ path: `${folder}/${which}-no-solution.png` });
});
