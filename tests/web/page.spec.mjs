import { execFileSync } from "node:child_process";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { addShape, advanced, cell, expect, finished, hard, kind, open, paste, setSize, solve, test } from "./helpers.mjs";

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
  await addShape(page, "O tetromino");
  await addShape(page, "O tetromino");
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
  await paste(page, "A,8,B.10.10.10.10.10.10.10.10.B,8,A");   // two pairs, corner to corner
  await solve(page);
  await expect(page.locator("#status")).toContainText("the A path and the B path would have to cross");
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
  await expect(page.getByRole("button", { name: "One more of piece a" })).toBeFocused();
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
    await advanced(page);
    await page.click("#copy-text");
    await expect(page.locator("#copied-text")).toContainText(/copied|clipboard/);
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
  await expect(page.locator("#paste-error")).toBeVisible();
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

test("shapes are added by their picture, and counted with minus and plus", async ({ page }) => {
  await open(page);
  await page.check('input[name="type"][value="tiling"]');
  await addShape(page, "L tetromino");
  await addShape(page, "X pentomino");                       // under More shapes
  await expect(page.locator("#pieces .piece")).toHaveCount(2);
  await expect(page.locator("#pieces .piece .shape > .on")).toHaveCount(9);
  const fewer = page.getByRole("button", { name: "One fewer of piece a" });
  await expect(fewer).toBeDisabled();
  await page.getByRole("button", { name: "One more of piece a" }).click();
  await page.getByRole("button", { name: "One more of piece a" }).click();
  await expect(page.getByLabel("How many of piece a")).toHaveValue("3");
  await expect(page.getByText("Piece d", { exact: true })).toBeVisible();
  await expect(page.locator("#area")).toContainText("the pieces have 17. Add 19 more.");
  await fewer.click();
  await expect(page.getByLabel("How many of piece a")).toHaveValue("2");
  await page.getByRole("button", { name: "Remove piece c" }).click();
  await expect(page.locator("#pieces .piece")).toHaveCount(1);
});

test("a piece is drawn by dragging, finished with Done, and can be edited again", async ({ page }) => {
  await open(page);
  await page.check('input[name="type"][value="tiling"]');
  await setSize(page, 3, 2);
  await page.click("#add-piece");                            // Draw your own
  const squares = page.locator(".piece.editing .piece-grid button");
  await expect(squares.first()).toBeFocused();
  await squares.first().scrollIntoViewIfNeeded();
  const centre = async (i) => {
    const box = await squares.nth(i).boundingBox();
    return [box.x + box.width / 2, box.y + box.height / 2];
  };
  const drag = async (from, to) => {
    await squares.nth(from).scrollIntoViewIfNeeded();
    await page.mouse.move(...await centre(from));
    await page.mouse.down();
    await page.mouse.move(...await centre(to), { steps: 12 });
    await page.mouse.up();
  };
  const filled = page.locator('.piece.editing .piece-grid button[aria-pressed="true"]');
  await drag(0, 2);
  await expect(filled).toHaveCount(3);
  await expect(page.locator("#area")).toContainText("the pieces have 3.");
  await drag(2, 1);                                          // starting on a filled square rubs out
  await expect(filled).toHaveCount(1);
  await squares.nth(1).click();                              // a plain tap still works after a drag
  await expect(filled).toHaveCount(2);
  await squares.nth(2).click();
  await page.getByRole("button", { name: "Done drawing piece a" }).click();
  await expect(page.locator(".piece-grid")).toHaveCount(0);
  await expect(page.locator(".piece .shape > .on")).toHaveCount(3);
  await page.getByRole("button", { name: "One more of piece a" }).click();
  await solve(page);
  await expect(page.locator("#grid .cell.placed")).toHaveCount(6);
  await page.getByRole("button", { name: "Edit shape of piece a" }).click();
  await expect(filled).toHaveCount(3);
});

test("finishing a blank piece removes it", async ({ page }) => {
  await open(page);
  await page.check('input[name="type"][value="tiling"]');
  await page.click("#add-piece");
  await page.getByRole("button", { name: "Done drawing piece a" }).click();
  await expect(page.locator("#pieces .piece")).toHaveCount(0);
  await expect(page.locator("#add-piece")).toBeFocused();
});

test("the command line text is under Advanced and says where the tool is", async ({ page }) => {
  await open(page);
  await expect(page.locator("#text")).toBeHidden();
  await expect(page.locator("#copy-link")).toBeVisible();
  await advanced(page);
  await expect(page.locator("#advanced")).toContainText("command line version");
  await expect(page.getByRole("link", { name: "GitHub" })).toHaveAttribute(
    "href", "https://github.com/JohnWestlund/puzzle-solvers");
  await paste(page, "A,2,B.4.A,2,B");
  await expect(page.locator("#command")).toHaveText(
    "python -m puzzlesolvers numberlink -g 'A,2,B.4.A,2,B'");
  await paste(page, "-b '4.4' -p '2.2' '2.2'");
  await expect(page.locator("#command")).toHaveText(
    "python -m puzzlesolvers tiling -b '4.4' -p '2.2' '2.2'");
});

test("the line above the grid says what a tap will do", async ({ page }) => {
  await open(page);
  await page.click("#clear");
  const next = page.locator("#next");
  await expect(next).toHaveText("Next tap places A.");
  await cell(page, 0, 0).click();
  await expect(next).toHaveText("Next tap places the second A.");
  await cell(page, 1, 0).click();
  await expect(next).toHaveText("Next tap places B.");
  await page.check('input[name="tool"][value="wall"]');
  await expect(next).toHaveText("Tap or drag to add walls.");
});

test("a label with a quote cannot put anything else into the command", async ({ page }) => {
  await open(page, "./#g=A,'%26id%26',B.B,'%26id%26',A");
  await advanced(page);
  const command = await page.locator("#command").textContent();
  // what a shell makes of the arguments: one grid, nothing run
  const words = execFileSync("sh", ["-c",
    `printf '%s\\n' ${command.replace("python -m puzzlesolvers ", "")}`]).toString().trim().split("\n");
  expect(words).toEqual(["numberlink", "-g", "A,'&id&',B.B,'&id&',A"]);
  const shown = await page.locator("#text").inputValue();
  await paste(page, `-g ${command.split(" -g ")[1]}`);      // and the page reads it back
  await expect(page.locator("#text")).toHaveValue(shown);
});

test("wide and tall pieces stay on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await open(page);
  const inside = () => page.evaluate(() => {
    const picture = document.querySelector("#pieces .piece:not(.editing) .shape");
    if (picture) {                        // every square of it in view, clear of the buttons
      const own = document.querySelector("#pieces .piece").getBoundingClientRect();
      const others = [...document.querySelectorAll("#pieces .piece button, #pieces .piece input")]
        .map((el) => el.getBoundingClientRect());
      for (const square of picture.children) {
        const at = square.getBoundingClientRect();
        if (at.left < own.left || at.right > own.right) return false;
        if (square.classList.contains("on") && others.some((o) => at.left < o.right - 1
            && o.left < at.right - 1 && at.top < o.bottom - 1 && o.top < at.bottom - 1)) return false;
      }
    }
    const box = document.querySelector("#tools-tiling").getBoundingClientRect();
    const card = document.querySelector("#pieces .piece").getBoundingClientRect();
    const [minus, plus] = [".fewer", ".more"].map((s) => document.querySelector(s).getBoundingClientRect());
    return document.documentElement.scrollWidth <= window.innerWidth
      && card.left >= box.left - 1 && card.right <= box.right + 1 && Math.abs(minus.top - plus.top) < 2;
  });
  for (const piece of ["4", "5", "10", "30", "1.1.1.1.1.1.1.1.1.1.1.1"]) {
    await open(page, `./#b=12.12&p=${piece}`);
    // From "./" only the part after # changes, so the page draws it a moment later.
    await expect(page.locator("#pieces .piece")).toHaveCount(1);
    expect(await inside(), piece).toBe(true);
    await page.click(".piece .edit");
    expect(await inside(), `${piece}, editing`).toBe(true);
    await page.goto("about:blank");
  }
  // a grid to be swiped is not painted by a finger; a small one is
  await open(page, "./#b=12.12&p=1.1.1.1.1.1.1.1.1.1.1.1");
  await page.click(".piece .edit");
  await expect(page.locator(".piece-grid")).toHaveClass(/pans/);
  await page.getByRole("button", { name: "Done drawing piece a" }).click();
  await page.click("#add-piece");
  await expect(page.locator(".piece.editing .piece-grid")).not.toHaveClass(/pans/);
});

test("a tap in the drawing grid does not move it", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 });
  await open(page, "./#b=6.6&p=1.1.1.1.1.1.1.1.1.1.1.1");
  await page.click(".piece .edit");
  const square = page.getByRole("button", { name: "Row 11, column 3" });
  await page.locator(".piece-grid").evaluate((el) => {
    el.scrollIntoView({ block: "center" });
    el.scrollTop = el.scrollHeight;
  });
  const before = await square.boundingBox();
  await page.mouse.click(before.x + before.width / 2, before.y + before.height / 2);
  await expect(square).toHaveAttribute("aria-pressed", "true");
  const after = await square.boundingBox();
  expect(Math.abs(after.y - before.y)).toBeLessThan(1);
  await square.click();                                     // and growing keeps the place too
  await page.getByRole("button", { name: "Row 13, column 4" }).click();
  expect(await page.locator(".piece-grid").evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
});

test("adding a column does not move the drawing grid", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await open(page, "./#b=6.6&p=4");
  await page.click(".piece .edit");
  const square = page.getByRole("button", { name: "Row 2, column 6" });
  const before = await square.boundingBox();
  await square.click();
  await expect(page.getByRole("button", { name: "Row 2, column 7" })).toHaveCount(1);
  const after = await square.boundingBox();
  expect(Math.abs(after.x - before.x)).toBeLessThan(1);
  expect(Math.abs(after.y - before.y)).toBeLessThan(1);
});

test("a small drawing grid is drawn by dragging on a phone held sideways", async ({ page }) => {
  await page.setViewportSize({ width: 667, height: 375 });
  await open(page);
  await page.check('input[name="type"][value="tiling"]');
  await page.click("#add-piece");
  await expect(page.locator(".piece-grid")).not.toHaveClass(/pans/);
});

test("bad tiling text is refused and says which part", async ({ page }) => {
  await open(page);
  const cells = await page.locator("#grid .cell").count();
  for (const [text, message] of [
    ["-b '2' -p ''", "Piece 1 is empty."],
    ["-b '2' -p '0'", "Piece 1 has no squares."],
    ["-b '2' -p '2' 'x'", "Piece 2: 'x' is not a number."],
    ["-b '2' -p '1,x'", "Piece 1: 'x' is not a number."],
    ["-b '2,x' -p '2'", "The board: 'x' is not a number."],
    ["-b '...' -p '1'", "The board has no squares to cover."],
    ["-b '2' -p '31'", "Piece 1 is wider than 30 squares."],
  ]) {
    await paste(page, text);
    await expect(page.locator("#paste-error")).toHaveText(`That text is not a puzzle. ${message}`);
    await expect(page.locator("#grid .cell")).toHaveCount(cells);     // nothing drawn
  }
  await page.goto("about:blank");
  await open(page, "./#b=2,x&p=2");
  await expect(page.locator("#paste-error")).toContainText("The board: 'x' is not a number.");
  await expect(page.locator("#paste-error")).toBeVisible();
  await page.goto("about:blank");
  await open(page, "./#p=2");
  await expect(page.locator("#paste-error")).toContainText("pieces but no board");
});

test("a label cannot carry a character a terminal would obey", async ({ page }) => {
  for (const code of ["%03", "%1B", "%C2%85", "%1C"]) {
    await page.goto("about:blank");
    await open(page, `./#g=A${code},B.B,A${code}`);
    await expect(page.locator("#paste-error")).toContainText("cannot be shown");
    const command = await page.locator("#command").textContent();
    expect(command).not.toMatch(/\p{Cc}/u);
  }
});

test("a label with quotes at its ends survives the text box", async ({ page }) => {
  await open(page, "./#g=%22a,B.B,%22a");
  await advanced(page);
  const shown = await page.locator("#text").inputValue();
  await page.click("#use-text");
  await expect(page.locator("#paste-error")).toHaveText("");
  await expect(page.locator("#text")).toHaveValue(shown);
  await expect(page.locator('.cell[data-x="0"][data-y="0"]')).toHaveAttribute("aria-label", /"a/);
});

test("a drawn piece is described in words, and the keyboard draws it", async ({ page }) => {
  await open(page);
  await page.check('input[name="type"][value="tiling"]');
  await page.click("#add-piece");
  await page.keyboard.press(" ");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press(" ");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press(" ");
  await page.keyboard.press("Tab");                          // past the grid at once
  await expect(page.getByLabel("How many of piece a")).toBeFocused();
  await page.getByRole("button", { name: "Row 2, column 2" }).focus();
  await page.keyboard.press("Escape");
  await expect(page.locator(".piece-grid")).toHaveCount(0);
  await expect(page.getByRole("img", { name: "3 squares. Row 1: columns 1, 2. Row 2: column 2." }))
    .toBeVisible();
  // an L shape can be grown to the left or above once it is edited again
  await page.click(".piece .edit");
  await expect(page.getByRole("button", { name: "Row 1, column 1" }))
    .toHaveAttribute("aria-pressed", "false");
  await expect(page.getByRole("button", { name: "Row 2, column 2" }))
    .toHaveAttribute("aria-pressed", "true");
});

test("one blank piece at most, and none left behind", async ({ page }) => {
  await open(page);
  await page.check('input[name="type"][value="tiling"]');
  await setSize(page, 2, 2);
  for (let i = 0; i < 3; i++) await page.click("#add-piece");
  await expect(page.locator("#pieces .piece")).toHaveCount(1);
  await expect(page.locator("#area")).toContainText("One piece is still blank.");
  await addShape(page, "O tetromino");
  await expect(page.locator("#pieces .piece")).toHaveCount(1);
  await page.click("#add-piece");
  await page.click("#solve");                                // the blank one is dropped
  await finished(page);
  await expect(page.locator("#status")).toContainText("only solution");
  await expect(page.locator("#pieces .piece")).toHaveCount(1);
});

test("minus keeps the keyboard's place when it reaches one", async ({ page }) => {
  await open(page, "./#b=4.4&p=2.2&p=2.2");
  await page.getByRole("button", { name: "One fewer of piece a" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("How many of piece a")).toBeFocused();
  await page.keyboard.press("Enter");                        // a second press adds nothing back
  await expect(page.getByLabel("How many of piece a")).toHaveValue("1");
});

test("drawing the text of a board with no pieces yet is not an error", async ({ page }) => {
  await open(page);
  await page.check('input[name="type"][value="tiling"]');
  await advanced(page);
  await page.click("#use-text");
  await expect(page.locator("#paste-error")).toHaveText("");
  await page.fill("#text", "-b '2.2'");
  await page.click("#use-text");
  await expect(page.locator("#paste-error")).toContainText("needs pieces");
});
