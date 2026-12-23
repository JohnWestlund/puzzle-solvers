// Star Battle: paint regions, have a puzzle made, solve, share.
import { advanced, expect, open, paste, test } from "./helpers.mjs";

const FOUR = "A,A,A,A.B,B,B,A.C,C,D,D.C,C,D,D";
const cell = (page, x, y) => page.locator(`.cell[data-x="${x}"][data-y="${y}"]`);
const stars = (page) => page.locator(".cell .star");
const solved = async (page) => {
  await page.click("#solve");
  await expect(page.locator("#solve")).toBeEnabled();
};

test.beforeEach(async ({ page }) => {
  await open(page);
  await page.check('input[name="type"][value="starbattle"]');
});

async function setSide(page, side) {
  await page.fill("#width", String(side));
  await page.locator("#width").press("Tab");
  await expect(page.locator("#height")).toHaveValue(String(side));      // always square
}

test("paint four regions and solve", async ({ page }) => {
  await setSide(page, 4);
  await expect(page.locator("#next")).toContainText("1 of 4 regions so far.");
  await expect(page.locator("#solve.lit")).toHaveCount(0);
  const rows = FOUR.split(".").map((row) => row.split(","));
  for (const letter of ["B", "C", "D"]) {
    await page.getByRole("button", { name: "New region" }).click();
    await expect(page.getByRole("button", { name: `Paint region ${letter}` }))
      .toHaveAttribute("aria-pressed", "true");
    for (const [y, row] of rows.entries()) {
      for (const [x, label] of row.entries()) {
        if (label === letter) await cell(page, x, y).click();
      }
    }
  }
  await expect(page.locator("#next")).toContainText("4 regions: all there.");
  await expect(page.getByRole("button", { name: "New region" })).toHaveCount(0);
  await expect(page.locator("#solve.lit")).toHaveCount(1);
  await solved(page);
  await expect(page.locator("#status")).toContainText("This is the only solution.");
  await expect(page.locator("#rating")).toContainText(/Difficulty: \w/);
  await expect(stars(page)).toHaveCount(4);
  for (const [x, y] of [[2, 0], [0, 1], [3, 2], [1, 3]]) {
    await expect(cell(page, x, y)).toHaveAttribute("aria-label", /, with a star$/);
  }
  // painting again takes the answer away
  await cell(page, 0, 0).click();
  await expect(stars(page)).toHaveCount(0);
});

test("the keyboard paints: letters choose a region, arrows move", async ({ page }) => {
  await setSide(page, 4);
  await cell(page, 0, 1).focus();
  await page.keyboard.press("b");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Space");
  await expect(cell(page, 1, 1)).toHaveAttribute("aria-label", "Row 2, column 2: region B");
  await expect(page.getByRole("button", { name: "Paint region B" }))
    .toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Paint region A" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Paint region A" })).toBeFocused();
  await cell(page, 1, 1).focus();
  await page.keyboard.press("Enter");
  await expect(cell(page, 1, 1)).toHaveAttribute("aria-label", "Row 2, column 2: region A");
});

test("dragging paints across squares", async ({ page }) => {
  await setSide(page, 4);
  await page.getByRole("button", { name: "New region" }).click();
  await cell(page, 0, 0).scrollIntoViewIfNeeded();
  const from = await cell(page, 0, 1).boundingBox();
  const to = await cell(page, 3, 1).boundingBox();
  await page.mouse.move(from.x + 5, from.y + 5);
  await page.mouse.down();
  await page.mouse.move(to.x + 5, to.y + 5, { steps: 12 });
  await page.mouse.up();
  for (let x = 0; x < 4; x++) {
    await expect(cell(page, x, 1)).toHaveAttribute("aria-label", `Row 2, column ${x + 1}: region B`);
  }
});

for (const [count, side] of [["1", 8], ["2", 8]]) {
  test(`make a puzzle with ${count} star(s) and solve it`, async ({ page }) => {
    await page.selectOption("#stars", count);
    await setSide(page, side);
    await page.click("#make");
    await expect(page.locator("#status")).toContainText("A new puzzle is on the board.");
    await expect(page.locator("#next")).toContainText(`${side} regions: all there.`);
    await expect(stars(page)).toHaveCount(0);              // the answer is not given away
    await solved(page);
    await expect(page.locator("#status")).toContainText("This is the only solution.");
    await expect(stars(page)).toHaveCount(side * Number(count));
  });
}

test("the heavy lines are where the regions change", async ({ page }) => {
  await paste(page, `-g ${FOUR} --stars 1`);
  await expect(cell(page, 0, 0)).toHaveClass(/edge-s/);
  await expect(cell(page, 0, 0)).not.toHaveClass(/edge-[new]/);
  const width = (x, y) => cell(page, x, y).evaluate((el) => getComputedStyle(el, "::after").borderBottomWidth);
  expect(await width(0, 0)).toBe("3px");
  expect(await width(0, 2)).toBe("0px");                  // the same region below
});

test("cancelling while it makes one leaves a page that works", async ({ page }) => {
  for (const before of ["solved", "no answer"]) {
    await page.selectOption("#example", { label: before === "solved" ? "6 × 6, one star" : "No answer" });
    await page.click("#load-example");
    await solved(page);
    await setSide(page, 12);
    await setSide(page, 11);
    await solved(page);
    // Escape in the same breath, so the puzzle cannot be made first
    await page.evaluate(() => {
      document.querySelector("#make").click();
      document.querySelector("#cancel").click();
    });
    await expect(page.locator("#status")).toHaveText("Cancelled.");
    await expect(page.locator("#rating")).toHaveText("");
    await expect(page.locator("#rate")).toBeHidden();
    await expect(page.locator("#solve")).toBeEnabled();
  }
});

test("a made puzzle gives the keyboard back its place", async ({ page }) => {
  await page.locator("#make").focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#status")).toContainText("A new puzzle is on the board.");
  await expect(page.locator("#make")).toBeFocused();
});

test("a size too large to make is refused in words", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 });
  await setSide(page, 16);
  await page.click("#make");
  await expect(page.locator("#status")).toContainText("from 4 × 4 to 12 × 12");
  await expect(page.locator("#status")).toBeInViewport();
  await expect(page.locator("#solve")).toBeEnabled();
});

test("no answer, several answers, and a board with too few regions", async ({ page }) => {
  await page.selectOption("#example", { label: "No answer" });
  await page.click("#load-example");
  await solved(page);
  await expect(page.locator("#status")).toHaveText(/^No solution\./);
  await page.selectOption("#example", { label: "More than one answer" });
  await page.click("#load-example");
  await solved(page);
  await expect(page.locator("#status")).toContainText("more than one solution");
  await page.click("#clear");
  await solved(page);
  await expect(page.locator("#status")).toContainText(/No solution\. A \d+ × \d+ board needs exactly/);
});

test("a shared link and the command line text bring the puzzle back", async ({ page }) => {
  await paste(page, `-g ${FOUR} --stars 1`);
  await expect(page.locator("#command"))
    .toHaveText(`python -m puzzlesolvers starbattle -g '${FOUR}' --stars 1`);
  await page.click("#copy-link");
  const link = await page.evaluate(() => `./${location.hash}`);      // what Copy link wrote
  expect(decodeURIComponent(link)).toBe(`./#s=${FOUR}&k=1`);
  await page.goto("about:blank");
  await open(page, link);
  await expect(page.locator('input[value="starbattle"]')).toBeChecked();
  await expect(cell(page, 3, 1)).toHaveAttribute("aria-label", "Row 2, column 4: region A");
  await solved(page);
  await expect(stars(page)).toHaveCount(4);
  // bare region text is read as regions here
  await paste(page, "A,A.B,B");
  await expect(page.locator('input[value="starbattle"]')).toBeChecked();
  await expect(page.locator("#width")).toHaveValue("2");
  await advanced(page);
  await page.fill("#text", "-g A,B.A --stars 1");
  await page.click("#use-text");
  await expect(page.locator("#paste-error")).not.toHaveText("");
});

test("a link that asks too much says so", async ({ page }) => {
  await page.goto("about:blank");
  await open(page, "./#s=A,A.B,B&k=9");
  await expect(page.locator("#paste-error")).toContainText("stars");
});

test("the page fits a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  for (const label of ["10 × 10, two stars", "6 × 6, one star"]) {
    await page.selectOption("#example", { label });
    await page.click("#load-example");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  }
});
