import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { cell, expect, finished, hard, kind, open, paste, setSize, solve, test } from "./helpers.mjs";

// A 12 x 12 puzzle that solves quickly but takes a few seconds to rate
// (generate() with 13 pairs, seed 39).
const SLOW_TO_RATE = "9,C,2.7,C,1,A,D,1.1,K,N,1,B,2,D,4.4,A,7.I,B,6,E,1,H,1.5,H,2,G,1,E,1.2,K,2,F,6.6,J,1,J,3.2,O,7,L,1.2,I,4,M,1,M,2.1,O,3,N,1,F,L,3.3,G,8";

test("draw a Numberlink puzzle and solve it", async ({ page }) => {
  await open(page);
  await page.click("#clear");
  await setSize(page, 3, 3);
  for (const y of [0, 1, 2]) {
    await cell(page, 0, y).click();
    await cell(page, 2, y).click();
  }
  await expect(page.locator("#text")).toHaveValue("A,1,A.B,1,B.C,1,C");
  await solve(page);
  await expect(page.locator("#status")).toContainText("only solution");
  await expect(cell(page, 1, 1)).toHaveAttribute("aria-label", "Row 2, column 2: on path B");
  await expect(page.locator("#solution-text")).toHaveText("A a A\nB b B\nC c C");
  await expect(page.locator("#rating")).toContainText("Difficulty: very easy");
  await cell(page, 0, 0).click();           // an edit throws the old answer away
  await expect(page.locator("#status")).toContainText("Changed");
  await expect(page.locator("#solution-text")).toBeHidden();
});

test("walls can be painted by dragging", async ({ page, hasTouch }) => {
  test.skip(!!hasTouch, "drag is exercised with a mouse");
  await open(page);
  await page.click("#clear");
  await page.check('input[name="tool"][value="wall"]');
  const from = await cell(page, 0, 0).boundingBox();
  const to = await cell(page, 3, 0).boundingBox();
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 12 });
  await page.mouse.up();
  await expect(page.locator("#grid .cell.wall")).toHaveCount(4);
  await expect(page.locator("#text")).toHaveValue("-g '\\-4,1.5.5.5.5'");
  await cell(page, 0, 0).click();           // a plain click still toggles
  await expect(page.locator("#grid .cell.wall")).toHaveCount(3);
});

test("the keyboard alone can draw and solve", async ({ page }) => {
  await open(page);
  await page.click("#clear");
  await setSize(page, 3, 2);
  await cell(page, 0, 0).focus();
  for (const key of ["a", "ArrowRight", "ArrowRight", "a", "ArrowDown", "b", "Home", "b"]) {
    await page.keyboard.press(key);
  }
  await expect(page.locator("#text")).toHaveValue("A,1,A.B,1,B");
  await page.keyboard.press("Delete");
  await expect(cell(page, 0, 1)).toHaveAttribute("aria-label", "Row 2, column 1: empty");
  await page.keyboard.press("#");
  await expect(cell(page, 0, 1)).toHaveAttribute("aria-label", "Row 2, column 1: wall");
  await page.keyboard.press("Delete");
  await page.keyboard.press("Enter");       // the next letter: B again
  await expect(page.locator("#text")).toHaveValue("A,1,A.B,1,B");
  await page.locator("#solve").focus();
  await page.keyboard.press("Enter");
  await finished(page);
  await expect(page.locator("#status")).toContainText("only solution");
  await expect(page.locator("#solve")).toBeFocused();
});

test("draw a tiling and solve it", async ({ page }) => {
  await open(page);
  await page.check('input[name="type"][value="tiling"]');
  await setSize(page, 5, 2);
  await cell(page, 4, 0).click();
  await cell(page, 4, 1).click();
  await page.selectOption("#preset", "O tetromino");
  await page.click("#add-piece");
  await page.click("#add-piece");
  await expect(page.locator("#pieces .piece")).toHaveCount(1);
  await expect(page.getByLabel("How many of piece a")).toHaveValue("2");
  await expect(page.locator("#area")).toHaveText(
    "The board has 8 squares to cover; the pieces have 8.");
  await solve(page);
  await expect(page.locator("#status")).toContainText("only solution");
  await expect(page.locator("#grid .cell.placed")).toHaveCount(8);
  await expect(page.locator("#solution-text")).toContainText("A A B B");

  // a piece drawn square by square
  await page.click("#clear-pieces");
  await page.selectOption("#preset", "");
  await page.click("#add-piece");
  const piece = page.locator("#pieces .piece").first();
  await piece.getByRole("button", { name: "Row 1, column 1" }).click();
  await piece.getByRole("button", { name: "Row 1, column 2" }).click();
  await expect(page.locator("#area")).toContainText("the pieces have 2.");
  await page.getByLabel("How many of piece a").fill("4");
  await page.getByLabel("How many of piece a").press("Tab");
  await solve(page);
  await expect(page.locator("#status")).toContainText("more than one");
});

test("says when there is no solution, and why if it can", async ({ page }) => {
  await open(page);
  await paste(page, "A,3,B.5.A,3,B");
  await solve(page);
  expect(await kind(page)).toBe("none");
  await expect(page.locator("#status")).toContainText("No solution. Colour the squares");
  await paste(page, "-b '4.4' -p '3.-1,1' '3.-1,1' --rotate");
  await solve(page);
  expect(await kind(page)).toBe("none");
  await paste(page, "-b '3.3' -p '2.2'");
  await solve(page);
  await expect(page.locator("#status")).toContainText("cover 4 squares and the board has 6");
});

test("says when there is more than one solution", async ({ page }) => {
  await open(page);
  await page.selectOption("#example", { label: "More than one answer" });
  await page.click("#load-example");
  await expect(page.locator("#example option:checked")).toHaveText("More than one answer");
  await solve(page);
  expect(await kind(page)).toBe("multiple");
  await expect(page.locator("#status")).toContainText("more than one solution");
  await expect(page.locator("#rating")).toContainText("rough guide");
});

test("says what is wrong with an invalid puzzle or a bad paste", async ({ page }) => {
  await open(page);
  const before = await page.locator("#text").inputValue();
  for (const [text, message] of [
    ["-b '2.2'", "needs pieces"],
    ["999999999", "wider than 30"],
    ["--frobnicate", "does not understand"],
    ["hi there", "space in it"],
  ]) {
    await paste(page, text);
    await expect(page.locator("#paste-error")).toContainText(message);
    await expect(page.locator("#grid .cell")).toHaveCount(25);
  }
  await paste(page, before);
  await expect(page.locator("#paste-error")).toHaveText("");

  await paste(page, "A,2.3");
  await solve(page);
  await expect(page.locator("#status")).toContainText("Letter A is on 1 square");
  await page.click("#clear");
  await solve(page);
  await expect(page.locator("#status")).toContainText("at least one pair");
});

test("Cancel stops a long solve, and the page still works", async ({ page }) => {
  await open(page);
  await paste(page, hard(14));
  await page.click("#solve");
  await page.waitForTimeout(1500);
  expect(await kind(page)).toBe("busy");
  await expect(page.locator("#status")).toContainText("Still working", { timeout: 15_000 });
  // the page answers while the solver is busy
  await expect(page.locator("#cancel")).toBeEnabled();
  const before = Date.now();
  await page.click("#cancel");
  await expect(page.locator("#status")).toHaveText("Cancelled.");
  expect(Date.now() - before).toBeLessThan(2000);
  await expect(page.locator("#grid [tabindex='0']")).toBeFocused();
  await paste(page, "A,2,A");
  await expect(page.locator("#solve")).toBeEnabled();
  await solve(page);
  await expect(page.locator("#status")).toContainText("only solution");

  await paste(page, hard(14));              // and Escape does the same
  await page.click("#solve");
  await page.waitForTimeout(500);
  await page.keyboard.press("Escape");
  await expect(page.locator("#status")).toHaveText("Cancelled.");
});

test("Cancel during the rating keeps the answer", async ({ page }) => {
  await open(page);
  await paste(page, SLOW_TO_RATE);
  await page.click("#solve");
  await expect(page.locator("#rating")).toContainText("Working out");
  await page.click("#cancel");
  await expect(page.locator("#rating")).toContainText("cancelled");
  await expect(page.locator("#status")).toContainText("only solution");
  await expect(page.locator("#solution-text")).toBeVisible();
});

test("a large puzzle is rated only when asked", async ({ page }) => {
  await open(page);
  await page.selectOption("#example", { label: "12 × 12" });
  await page.click("#load-example");
  await solve(page);
  await expect(page.locator("#rate")).toBeHidden();
  await expect(page.locator("#rating")).toContainText("Difficulty:");
  await page.check('input[name="type"][value="tiling"]');
  await page.selectOption("#example", { label: "Twelve pentominoes, 10 × 6" });
  await page.click("#load-example");
  await solve(page);
  await expect(page.locator("#status")).toContainText("more than one");
  await expect(page.locator("#rating")).toContainText("can take many minutes");
  await page.click("#rate");
  await expect(page.locator("#rating")).toContainText("Working out");
  await page.click("#cancel");
  await expect(page.locator("#rating")).toContainText("cancelled");
  await expect(page.locator("#rate")).toBeVisible();
  await expect(page.locator("#solution-text")).toBeVisible();
  await expect(page.locator("#solve")).toBeEnabled();
});

test("a link opened over an answer replaces it", async ({ page }) => {
  await open(page);
  await solve(page);
  await expect(page.locator("#status")).toContainText("only solution");
  await page.evaluate(() => { location.hash = "#b=4.4&p=2.2&p=2.2"; });
  await expect(page.locator("#text")).toHaveValue("-b '4.4' -p '2.2' '2.2'");
  await expect(page.locator("#status")).toHaveText("Changed since it was last solved.");
  await expect(page.locator("#solution-text")).toBeHidden();
  await solve(page);
  await expect(page.locator("#status")).toContainText("only solution");
});

test("changing a count keeps the keyboard's place, and a blank piece spoils no link", async ({ page }) => {
  await open(page);
  await paste(page, "-b '4.4' -p '2.2' '2.2'");
  const count = page.getByLabel("How many of piece a");
  await count.fill("3");
  await count.press("Tab");
  await expect(page.getByRole("button", { name: "Remove piece a" })).toBeFocused();
  await page.selectOption("#preset", "");
  await page.click("#add-piece");
  await expect(page.getByText("Piece d", { exact: true })).toBeVisible();
  await page.click("#copy-link");
  const link = page.url();
  await page.goto("about:blank");
  await open(page, link);
  await expect(page.locator("#text")).toHaveValue("-b '4.4' -p '2.2' '2.2' '2.2'");
});

test("a grid too big for the screen can be swiped", async ({ page, viewport }) => {
  await open(page);
  await page.check('input[name="type"][value="tiling"]');
  await expect(page.locator("#grid")).not.toHaveClass(/pans/);
  await setSize(page, 30, 8);
  const narrow = viewport.width < 700;
  await expect(page.locator("#grid")).toHaveClass(narrow ? /pans/ : /painting/);
  await expect(page.locator("#grid .cell").first())
    .toHaveCSS("touch-action", narrow ? "manipulation" : /none|manipulation/);
});

test("a grid that starts with a wall is copied as the command line needs it", async ({ page }) => {
  await open(page);
  await paste(page, "-g '\\-1,A,2.B,2,A.3,B'");
  await expect(page.locator("#text")).toHaveValue("-g '\\-1,A,2.B,2,A.3,B'");
});

test("warns about a puzzle likely to be too large", async ({ page }) => {
  await open(page);
  await expect(page.locator("#size-warning")).toBeHidden();
  await setSize(page, 20, 20);
  await expect(page.locator("#size-warning")).toContainText("too large for the browser");
  await setSize(page, 18, 18);
  await expect(page.locator("#size-warning")).toBeHidden();
  await setSize(page, 99, 0);
  await expect(page.locator("#width")).toHaveValue("30");
  await expect(page.locator("#height")).toHaveValue("1");
});

test("a link carries the puzzle", async ({ page }) => {
  await open(page);
  for (const text of ["-g '\\-1,A,2.B,2,A.3,B' --no-fill",
    "-b '\\-1,3.4' -p '4' '2.-1,1' --rotate --reflect"]) {
    await paste(page, text);
    const shown = await page.locator("#text").inputValue();
    await page.click("#copy-text");
    await expect(page.locator("#copied")).toContainText(/copied|clipboard/);
    await page.click("#copy-link");
    const link = page.url();
    expect(link).toContain("#");
    await page.goto("about:blank");
    await open(page, link);
    await expect(page.locator("#text")).toHaveValue(shown);
  }
  await page.goto("about:blank");
  await open(page, "./#g=A,A,A");           // a bad link says so at the solve
  await solve(page);
  await expect(page.locator("#status")).toContainText("Letter A is on 3 squares");
  await page.goto("about:blank");
  await open(page, "./#g=999");
  await expect(page.locator("#paste-error")).toContainText("The link does not hold a puzzle");
});

test("nothing leaves the page's own folder, and nothing is kept about the visitor", async ({ page, context, baseURL }) => {
  const addresses = [];
  context.on("request", (request) => addresses.push(request.url()));
  await open(page);
  await solve(page);
  await expect(page.locator("#engine")).toContainText("works offline");
  await paste(page, "-b '4.4' -p '2.2' '2.2'");
  await solve(page);
  const outside = addresses.filter((url) => !url.startsWith(baseURL) && !/^(blob|data):/.test(url));
  expect(outside).toEqual([]);
  expect(await context.cookies()).toEqual([]);
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0]);
  await page.click("text=Licences");
  const links = await page.locator("li a").evaluateAll((list) => list.map((a) => a.href));
  expect(links.length).toBeGreaterThanOrEqual(9);
  for (const link of links) {
    expect(link.startsWith(baseURL)).toBe(true);
    expect((await page.request.get(link)).status()).toBe(200);
  }
});

test("works without a server after the first load", async ({ page }, info) => {
  const port = 8800 + info.workerIndex + Math.floor(Math.random() * 500);
  const folder = fileURLToPath(new URL("../../dist", import.meta.url));
  const server = spawn("python3", ["-m", "http.server", String(port), "--bind", "127.0.0.1", "-d", folder],
    { stdio: "ignore" });
  const address = `http://127.0.0.1:${port}/web/`;
  try {
    await expect.poll(() => page.request.get(address).then((r) => r.status(), () => 0)).toBe(200);
    await open(page, address);
    await expect(page.locator("#engine")).toContainText("works offline");
  } finally {
    const gone = new Promise((done) => server.once("exit", done));
    server.kill();
    await gone;
  }
  await expect(page.request.get(address)).rejects.toThrow();     // really gone
  await page.reload();
  await expect(page.locator("#solve")).toBeEnabled();
  await solve(page);
  await expect(page.locator("#status")).toContainText("only solution");
  await open(page, `${address}#g=A,2,A`);
  await solve(page);
  await expect(page.locator("#status")).toContainText("only solution");
});

test("controls have names, and the layout fits the screen", async ({ page }) => {
  await open(page);
  for (const type of ["numberlink", "tiling"]) {
    await page.check(`input[name="type"][value="${type}"]`);
    if (type === "tiling") await page.click("#add-piece");
    const unnamed = await page.locator("button, input, select, textarea, [role=gridcell], [role=grid]")
      .evaluateAll((list) => list.filter((el) => el.offsetParent !== null && !(
        el.labels?.length || el.getAttribute("aria-label") || el.getAttribute("aria-labelledby")
        || el.textContent.trim())).map((el) => el.outerHTML));
    expect(unnamed).toEqual([]);
    const small = await page.locator("button, select, input[type=number]")
      .evaluateAll((list) => list.filter((el) => el.offsetParent !== null)
        .map((el) => el.getBoundingClientRect())
        .filter((box) => box.height < 24 || box.width < 24).length);
    expect(small).toBe(0);
  }
  await expect(page.getByRole("grid")).toHaveCount(1);
  await expect(page.getByRole("gridcell")).toHaveCount(36);
  await page.check('input[name="type"][value="numberlink"]');
  await setSize(page, 12, 12);
  const fits = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  expect(fits).toBe(true);
});
