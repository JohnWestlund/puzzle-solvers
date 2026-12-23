// The sounds, movement, replay and "ready to try" light. Headless browsers have
// no speaker, so these count what the page starts, not what anyone hears.
import { addShape, cell, expect, finished, hard, open, paste, setSize, solve, test } from "./helpers.mjs";

/** Note every sound and animation the page starts, and when. */
async function record(page) {
  await page.addInitScript(() => {
    window.sounds = [];
    window.moves = [];
    const Audio = window.AudioContext ?? window.webkitAudioContext;
    const make = Audio.prototype.createOscillator;
    Audio.prototype.createOscillator = function () {
      const source = make.call(this);
      const start = source.start.bind(source);
      const stop = source.stop.bind(source);
      let from = 0;
      source.start = (when) => { from = when; start(when); };
      source.stop = (when) => {
        const ms = Math.round((when - from) * 1000);
        window.sounds.push({
          name: { 15: "tick", 30: "click", 100: "note" }[ms] ?? `${ms} ms`,
          at: performance.now(),
        });
        stop(when);
      };
      return source;
    };
    const animate = Element.prototype.animate;
    Element.prototype.animate = function (frames, options) {
      window.moves.push({ id: options.id, el: this });
      return animate.call(this, frames, options);
    };
  });
}

const sounds = (page) => page.evaluate(() => window.sounds.map((s) => s.name));
const moves = (page, id) =>
  page.evaluate((id) => window.moves.filter((m) => m.id === id).length, id);
/** Animations whose square is still on the page: a redraw would have wiped them. */
const lasting = (page, id) => page.evaluate((id) =>
  window.moves.filter((m) => m.id === id && m.el.isConnected).length, id);
const gaps = async (page) => {
  const at = await page.evaluate(() => window.sounds.map((s) => s.at));
  return at.slice(1).map((time, i) => time - at[i]);
};
const box = (page, selector) => page.locator(selector).boundingBox();
const forget = (page) => page.evaluate(() => { window.sounds = []; window.moves = []; });

async function load(page, type, name) {
  await page.check(`input[name="type"][value="${type}"]`);
  await page.selectOption("#example", { label: name });
  await page.click("#load-example");
}

/** What is drawn at each change during the replay that follows, and how long it takes. */
const replayOf = (page, what) => page.evaluate((what) => new Promise((done) => {
  const readers = {
    paths: () => [...new Set([...document.querySelectorAll("#grid .through")]
      .map((el) => el.textContent))].sort().join(""),
    arms: () => document.querySelectorAll("#grid .arm").length,
    pieces: () => {
      const marks = [...document.querySelectorAll("#grid .mark")].map((el) => el.textContent);
      return marks.sort().join("");
    },
  };
  const frames = [];
  const button = document.getElementById("show-all");
  let began = null;
  const step = () => {
    if (!button.hidden) began ??= performance.now();
    if (began !== null) {
      const now = readers[what]();
      if (now !== frames.at(-1)) frames.push(now);
      if (button.hidden) return done({ frames, ms: performance.now() - began });
    }
    requestAnimationFrame(step);
  };
  step();
}), what);

/** Solve with the page's clock stopped, then run the replay frame by frame: a
 *  busy machine then cannot bunch the frames up and change what is measured. */
async function replayByHand(page, what) {
  await page.clock.install({ time: 0 });
  await page.clock.pauseAt(60_000);
  await forget(page);
  await page.click("#solve");
  await expect(page.locator("#show-all")).toBeVisible();
  const watching = replayOf(page, what);
  return {
    async run() {
      await page.clock.runFor(6000);   // past the limit, to measure an overrun
      return watching;
    },
  };
}

const gridHtml = (page) => page.locator("#grid").innerHTML();
const onPath = (page) => page.locator('#grid .cell[aria-label*="on path"]').count();

test.beforeEach(async ({ page }) => {
  await record(page);
  await open(page);
});

test("a Numberlink answer arrives one path at a time, with a click for each", async ({ page }) => {
  await load(page, "numberlink", "5 × 5, one answer");
  const replay = await replayByHand(page, "arms");
  await expect(page.locator("#status")).toContainText("Solved in");
  await expect(page.locator("#solution-text")).toBeHidden();
  const all = await onPath(page);        // named from the start, for screen readers
  const { frames } = await replay.run();
  await finished(page);
  await expect(page.locator("#solution-text")).toBeVisible();
  expect(await onPath(page)).toBe(all);
  expect(frames.length).toBeGreaterThan(6);                 // it grew, step by step
  expect(frames).toEqual([...frames].sort((a, b) => a - b));
  expect(await sounds(page)).toEqual(Array(6).fill("click"));
  expect(await moves(page, "swell")).toBe(12);              // both letters of six pairs
  expect(await lasting(page, "swell")).toBe(12);            // the last one too
  expect(await moves(page, "shake")).toBe(0);
  const between = (await gaps(page)).sort((a, b) => a - b);
  expect(between[2]).toBeGreaterThan(340);                  // 300 ms and a 100 ms pause
  expect(between[2]).toBeLessThan(470);
  const shown = await gridHtml(page);
  await page.emulateMedia({ reducedMotion: "reduce" });     // the answer at once
  await solve(page);
  expect(await gridHtml(page)).toBe(shown);
});

test("a tiling answer places one whole piece at a time, in letter order", async ({ page }) => {
  await load(page, "tiling", "Tetrominoes around holes");
  await forget(page);
  const watching = replayOf(page, "pieces");
  await page.click("#solve");
  const { frames } = await watching;
  const whole = [..."ABCDEFGH"].map((_, k) => [..."ABCDEFGH".slice(0, k + 1)]
    .map((letter) => letter.repeat(4)).join(""));
  expect(frames.filter((f) => f !== "")).toEqual(whole);
  expect(await sounds(page)).toEqual(Array(8).fill("click"));
  expect(await moves(page, "settle")).toBe(32);
});

test("a big puzzle replays within 4 seconds, with clicks spaced out", async ({ page }) => {
  await load(page, "numberlink", "12 × 12");
  const { ms } = await (await replayByHand(page, "paths")).run();
  expect(ms).toBeLessThanOrEqual(4016);                     // 4 s, to the frame
});

test("clicks that would crowd each other are skipped", async ({ page }) => {
  // 64 pieces in 4 s is one every 62 ms
  await paste(page, `-b '${Array(8).fill("8").join(".")}' -p ${Array(64).fill("'1'").join(" ")}`);
  const { ms } = await (await replayByHand(page, "pieces")).run();
  expect(ms).toBeLessThanOrEqual(4016);
  expect(await moves(page, "settle")).toBe(64);
  const clicks = (await sounds(page)).length;
  expect(clicks).toBeGreaterThan(15);
  expect(clicks).toBeLessThan(55);
  expect(Math.min(...await gaps(page))).toBeGreaterThanOrEqual(75);
});

test("Show all ends on the same grid, and then it is quiet", async ({ page }) => {
  await load(page, "numberlink", "12 × 12");
  await page.click("#solve");
  await expect(page.locator("#show-all")).toBeVisible();
  await page.locator("#show-all").focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#show-all")).toBeHidden();
  await expect(page.locator("#solution-text")).toBeVisible();
  // Cancel while the difficulty is still being worked out, then Solve
  expect(await page.evaluate(() => document.activeElement.matches("#cancel, #solve"))).toBe(true);
  await finished(page);
  await expect(page.locator("#solve")).toBeFocused();
  const shown = await gridHtml(page);
  await forget(page);
  await page.waitForTimeout(600);
  expect(await sounds(page)).toEqual([]);
  expect(await gridHtml(page)).toBe(shown);
  await page.emulateMedia({ reducedMotion: "reduce" });    // the answer at once
  await solve(page);
  expect(await gridHtml(page)).toBe(shown);
});

test("editing or solving again stops a replay at once", async ({ page }) => {
  await load(page, "numberlink", "12 × 12");
  await page.click("#solve");
  await expect(page.locator("#grid .arm").first()).toBeAttached();
  await page.click("#clear");
  await forget(page);
  await page.waitForTimeout(600);
  await expect(page.locator("#grid .arm")).toHaveCount(0);
  await expect(page.locator("#show-all")).toBeHidden();
  await expect(page.locator("#solution-text")).toBeHidden();
  expect(await sounds(page)).toEqual([]);
  await load(page, "numberlink", "12 × 12");
  await page.click("#solve");
  await expect(page.locator("#grid .arm").first()).toBeAttached();
  await solve(page);                                        // again, mid-replay
  await expect(page.locator("#solution-text")).toBeVisible();
  await expect(page.locator("#status")).toContainText("only solution");
});

test("the grid shakes once, silently, only when there is no solution", async ({ page }) => {
  for (const type of ["numberlink", "tiling"]) {
    await forget(page);
    await load(page, type, "No answer");
    await expect(page.locator("#solve")).toHaveClass(/lit/);        // ready to try
    await expect(page.locator("#ready")).toHaveText("Ready to try");
    await solve(page);
    await expect(page.locator("#status")).toContainText("No solution");
    expect(await moves(page, "shake")).toBe(1);
    expect(await sounds(page)).toEqual([]);
  }
  await forget(page);
  await page.check('input[name="type"][value="numberlink"]');
  await paste(page, "A,3");                                        // a letter once
  await solve(page);
  await expect(page.locator("#status")).toHaveAttribute("data-kind", "error");
  await paste(page, hard(12));
  await page.click("#solve");
  await expect(page.locator("#status")).toHaveAttribute("data-kind", "busy");
  expect(await moves(page, "shake")).toBe(0);                      // still working
  await page.click("#cancel");
  await expect(page.locator("#status")).toHaveText("Cancelled.");
  expect(await moves(page, "shake")).toBe(0);
});

test("placing letters ticks, and completing a pair clicks", async ({ page }) => {
  await page.click("#clear");
  await forget(page);
  await cell(page, 0, 0).click();
  await cell(page, 4, 0).click();
  expect(await sounds(page)).toEqual(["tick", "click"]);
  expect(await moves(page, "swell")).toBe(3);               // one circle, then both
  await forget(page);
  await cell(page, 0, 0).click();                           // removing is quiet
  await page.click("#clear");
  expect(await sounds(page)).toEqual([]);
  await page.check('input[name="tool"][value="wall"]');
  for (const x of [0, 1, 2, 3]) await cell(page, x, 1).click();
  await cell(page, 0, 1).click();                           // a wall removed ticks too
  expect(await sounds(page)).toEqual(Array(5).fill("tick"));
  expect(await moves(page, "settle")).toBe(5);
  await expect(page.locator("#grid .wall")).toHaveCount(3);
  await page.check('input[name="tool"][value="letter"]');
  await page.click("#clear");
  for (let x = 0; x < 5; x++) for (const y of [0, 1]) await cell(page, x, y).click();
  await expect(page.locator("#grid .end")).toHaveCount(10);  // quick taps all land
});

test("a change of size ticks once and the new squares grow", async ({ page }) => {
  await forget(page);
  await page.click("#width");
  await setSize(page, 8, 5);
  expect(await sounds(page)).toEqual(["tick"]);
  expect(await moves(page, "grow")).toBe(15);
});

test("pieces snap in: a ready shape at once, a drawn one when finished", async ({ page }) => {
  await page.check('input[name="type"][value="tiling"]');
  await forget(page);
  await addShape(page, "T tetromino");
  expect(await sounds(page)).toEqual(["click"]);
  expect(await moves(page, "settle")).toBe(1);
  await forget(page);
  await page.click("#add-piece");
  expect(await sounds(page)).toEqual([]);                   // nothing drawn yet
  const squares = page.locator(".piece").nth(1).locator(".piece-grid button");
  for (const i of [0, 1, 2]) await squares.nth(i).click();
  expect(await sounds(page)).toEqual(["tick", "tick", "tick"]);
  await page.click("h1");
  await expect.poll(() => sounds(page)).toEqual(["tick", "tick", "tick", "click"]);
  await page.click("h1");
  await forget(page);
  await squares.nth(3).click();                             // drawn and undrawn again
  await squares.nth(3).click();
  await page.click("h1");
  await page.waitForTimeout(200);
  expect(await sounds(page)).toEqual(["tick", "tick"]);     // unchanged: no click
  await forget(page);
  await squares.nth(3).focus();                             // by keyboard alone
  await page.keyboard.press(" ");
  await page.locator("#width").focus();
  await page.keyboard.press("Shift");
  await expect.poll(() => sounds(page)).toEqual(["tick", "click"]);
  await squares.nth(3).click();                             // and put back as it was
  await page.click("h1");
  await expect.poll(() => sounds(page)).toEqual(["tick", "click", "tick", "click"]);
  await forget(page);
  await squares.nth(3).click();                             // finished by the next tap,
  await page.locator(".piece").first().locator("button.edit").click();   // on another piece
  await expect.poll(() => sounds(page)).toEqual(["tick", "click"]);
});

test("tiling is ready when the pieces match the open squares", async ({ page }) => {
  await page.check('input[name="type"][value="tiling"]');
  await setSize(page, 4, 2);
  await addShape(page, "O tetromino");
  const lit = page.locator("#solve.lit");
  await expect(lit).toHaveCount(0);
  await forget(page);
  await addShape(page, "O tetromino");
  await expect(lit).toHaveCount(1);
  await expect(page.locator("#ready")).toHaveText("Ready to try");
  await expect(page.locator("#area")).toHaveClass(/match/);
  expect(await moves(page, "glow")).toBe(1);
  await expect.poll(() => sounds(page)).toEqual(["click", "note", "note"]);
  await page.click("#add-piece");                           // counts match, one is blank
  await expect(lit).toHaveCount(0);
  await page.locator(".piece").nth(1).locator("button.remove").click();
  await expect(lit).toHaveCount(1);
  await page.waitForTimeout(300);
  await forget(page);
  await cell(page, 0, 0).click();                           // a hole
  await expect(lit).toHaveCount(0);
  await expect(page.locator("#ready")).toHaveText("");
  await expect(page.locator("#area")).not.toHaveClass(/match/);
  expect(await sounds(page)).toEqual(["tick"]);
});

test("Numberlink is ready when every letter has its partner", async ({ page }) => {
  await page.click("#clear");
  const lit = page.locator("#solve.lit");
  await expect(lit).toHaveCount(0);
  await forget(page);
  await cell(page, 0, 0).click();
  await cell(page, 4, 0).click();
  await expect(lit).toHaveCount(1);
  await cell(page, 0, 1).click();
  await expect(lit).toHaveCount(0);
  await cell(page, 4, 1).click();
  await expect(lit).toHaveCount(1);
  expect(await sounds(page)).toEqual(["tick", "click", "tick", "click"]);
  await page.waitForTimeout(1600);
  expect((await sounds(page)).slice(4)).toEqual(["note", "note"]);
  await solve(page);                                        // out until a change
  await expect(lit).toHaveCount(0);
  await page.check('input[name="tool"][value="wall"]');
  await expect(lit).toHaveCount(0);
  await cell(page, 2, 2).click();
  await expect(lit).toHaveCount(1);
});

test("a drag ticks at spaced moments, and the light waits for it to end", async ({ page }) => {
  await page.click("#clear");
  await cell(page, 0, 0).click();
  await cell(page, 4, 0).click();                           // ready: notes in 1 s
  await page.check('input[name="tool"][value="wall"]');
  await forget(page);
  // all in one go, so that the squares are painted well within 80 ms
  await page.evaluate(() => {
    const at = (x, y) => document.querySelector(`#grid .cell[data-x="${x}"][data-y="${y}"]`);
    const send = (target, type, over) => {
      const r = over.getBoundingClientRect();
      target.dispatchEvent(new PointerEvent(type, {
        bubbles: true, button: 0, pointerType: "mouse",
        clientX: r.x + r.width / 2, clientY: r.y + r.height / 2,
      }));
    };
    at(0, 2).scrollIntoView({ block: "center" });
    send(at(0, 2), "pointerdown", at(0, 2));
    for (const [x, y] of [[1, 2], [1, 1], [0, 1], [0, 0]]) send(at(x, y), "pointermove", at(x, y));
  });
  await expect(page.locator("#grid .wall")).toHaveCount(5);  // over a letter, too
  await page.waitForTimeout(1400);                          // still held down
  const heard = await sounds(page);                         // five squares, 1 or 2 ticks
  expect(heard.length).toBeLessThan(4);
  expect(new Set(heard)).toEqual(new Set(["tick"]));
  await expect(page.locator("#solve.lit")).toHaveCount(1);
  await page.evaluate(() => window.dispatchEvent(new PointerEvent("pointerup")));
  await expect(page.locator("#solve.lit")).toHaveCount(0);
  await page.waitForTimeout(300);
  expect(await sounds(page)).toEqual(heard);
});

test("taking things away is quiet, even when what is left is ready", async ({ page }) => {
  const lit = page.locator("#solve.lit");
  await page.click("#clear");
  await cell(page, 0, 0).click();
  await cell(page, 4, 0).click();
  await cell(page, 0, 1).click();                           // a letter without a partner
  await forget(page);
  await cell(page, 0, 1).click();                           // and it goes again
  await expect(lit).toHaveCount(1);
  await page.waitForTimeout(1400);
  expect(await sounds(page)).toEqual([]);
  await page.check('input[name="type"][value="tiling"]');
  await setSize(page, 2, 2);
  await cell(page, 0, 0).click();
  await addShape(page, "O tetromino");
  await expect(lit).toHaveCount(0);
  await page.waitForTimeout(300);
  await forget(page);
  await page.click("#clear");                               // now the piece fits
  await expect(lit).toHaveCount(1);
  await page.waitForTimeout(500);
  expect(await sounds(page)).toEqual([]);
});

test("the light stays on while a cancelled solver starts again", async ({ page }) => {
  await paste(page, hard(12));
  await page.click("#solve");
  await page.check('input[name="tool"][value="wall"]');
  await cell(page, 5, 5).click();                           // an edit ends the solve
  await expect(page.locator("#solve.lit")).toHaveCount(1, { timeout: 500 });
});

test("the grid and Show all are brought within reach", async ({ page }) => {
  await load(page, "tiling", "Twelve pentominoes, 10 × 6");   // Solve is far below the grid
  await page.click("#solve");
  await expect(page.locator("#show-all")).toBeInViewport({ ratio: 1 });
  const grid = await box(page, ".grid-scroll");
  const button = await box(page, "#show-all");
  expect(grid.y).toBeGreaterThanOrEqual(-1);
  expect(grid.y + grid.height).toBeLessThanOrEqual(button.y + 1);    // not on the grid
  await finished(page);
});

test("nothing moves about when a puzzle becomes ready or is replayed", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const where = async () => {
    const found = [];
    for (const selector of ["#solve", "#cancel", "#sound", "#status"]) {
      const at = await box(page, selector);
      const top = await box(page, "header");               // ignore scrolling
      found.push([selector, Math.round(at.x), Math.round(at.y - top.y), Math.round(at.height)]);
    }
    return found;
  };
  for (const forcedColors of ["none", "active"]) {
    await page.emulateMedia({ forcedColors });
    await page.click("#clear");
    await cell(page, 0, 0).click();
    const before = await where();
    await cell(page, 4, 0).click();
    await expect(page.locator("#solve.lit")).toHaveCount(1);
    expect(await where()).toEqual(before);
  }
  await load(page, "numberlink", "12 × 12");
  const before = await where();
  await page.click("#solve");
  await expect(page.locator("#show-all")).toBeVisible();
  const during = await where();
  expect(during.slice(0, 3)).toEqual(before.slice(0, 3));
  await page.check('input[name="type"][value="tiling"]');
  await setSize(page, 2, 1);
  const line = (await box(page, "#area")).height;
  await addShape(page, "Domino");
  await expect(page.locator("#area")).toHaveClass(/match/);
  expect((await box(page, "#area")).height).toBeCloseTo(line, 2);    // Firefox rounds
});

test("a loaded puzzle lights Solve without a sound", async ({ page }) => {
  await forget(page);
  await load(page, "numberlink", "7 × 7 with walls");
  await load(page, "tiling", "Tetrominoes around holes");
  await paste(page, "A,A");
  await expect(page.locator("#solve.lit")).toHaveCount(1);
  await page.waitForTimeout(1600);
  expect(await sounds(page)).toEqual([]);
});

test("with Sound off nothing plays, and the choice is not kept", async ({ page }) => {
  await expect(page.locator("#sound")).toBeChecked();
  await page.uncheck("#sound");
  await forget(page);
  await page.click("#clear");
  await cell(page, 0, 0).click();
  await cell(page, 4, 0).click();
  await page.waitForTimeout(1300);
  await solve(page);
  expect(await sounds(page)).toEqual([]);
  const stored = await page.evaluate(() =>
    [document.cookie, localStorage.length, sessionStorage.length]);
  expect(stored).toEqual(["", 0, 0]);
  await page.reload();
  await expect(page.locator("#sound")).toBeChecked();
});

test("with reduced motion nothing moves", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await load(page, "numberlink", "5 × 5, one answer");
  await forget(page);
  await solve(page);
  await expect(page.locator("#solution-text")).toBeVisible();
  expect(await sounds(page)).toEqual(["click"]);
  await load(page, "numberlink", "No answer");
  await solve(page);
  await expect(page.locator(".grid-scroll")).toHaveClass(/refused/);
  await page.waitForTimeout(700);
  await solve(page);                                        // a full second again
  await page.waitForTimeout(600);
  expect(await page.locator(".grid-scroll").getAttribute("class")).toContain("refused");
  await expect(page.locator(".grid-scroll")).not.toHaveClass(/refused/);
  await page.click("#clear");
  await cell(page, 0, 0).click();
  await page.click("#width");
  await setSize(page, 6, 5);
  await expect(page.locator("#solve.lit")).toHaveCount(0);
  expect(await page.evaluate(() => window.moves.length)).toBe(0);
});

test("drawing a piece by dragging ticks, finishing it clicks, and minus and plus tick", async ({ page }) => {
  await page.check('input[name="type"][value="tiling"]');
  await setSize(page, 3, 2);
  await page.click("#add-piece");
  const squares = page.locator(".piece.editing .piece-grid button");
  await squares.first().scrollIntoViewIfNeeded();
  const centre = async (i) => {
    const at = await squares.nth(i).boundingBox();
    return [at.x + at.width / 2, at.y + at.height / 2];
  };
  await forget(page);
  await page.mouse.move(...await centre(0));
  await page.mouse.down();
  await page.mouse.move(...await centre(4), { steps: 2 });    // quick: nothing is skipped
  await page.mouse.up();
  await expect(page.locator('.piece.editing button[aria-pressed="true"]')).toHaveCount(5);
  await expect(page.locator(".piece-grid button")).toHaveCount(30);        // it grew a column
  expect((await sounds(page)).filter((s) => s === "tick").length).toBeGreaterThan(0);
  expect(await sounds(page)).not.toContain("click");
  await page.locator('[aria-label="Row 1, column 5"]').click();
  await page.locator('[aria-label="Row 1, column 4"]').click();
  await forget(page);
  await page.getByRole("button", { name: "Done drawing piece a" }).click();
  await expect.poll(() => sounds(page)).toEqual(["click"]);
  expect(await moves(page, "settle")).toBe(1);
  await expect(page.locator("#solve.lit")).toHaveCount(0);
  await forget(page);
  await page.getByRole("button", { name: "One more of piece a" }).click();
  await expect(page.locator("#solve.lit")).toHaveCount(1);  // 2 x 3 squares fill 3 x 2
  await expect.poll(() => sounds(page)).toEqual(["tick", "note", "note"]);
  await forget(page);
  await page.getByRole("button", { name: "One fewer of piece a" }).click();
  expect(await sounds(page)).toEqual(["tick"]);
});

test("a drag that draws the last square needed lights Solve", async ({ page }) => {
  await page.check('input[name="type"][value="tiling"]');
  await setSize(page, 3, 1);
  await page.click("#add-piece");
  const squares = page.locator(".piece.editing .piece-grid button");
  await squares.first().scrollIntoViewIfNeeded();
  const from = await squares.nth(0).boundingBox();
  const to = await squares.nth(2).boundingBox();
  await page.mouse.move(from.x + 5, from.y + 5);
  await page.mouse.down();
  await page.mouse.move(to.x + 5, to.y + 5, { steps: 10 });
  await page.mouse.up();
  await expect(page.locator("#solve.lit")).toHaveCount(1);
});

test("taking a square off a piece that makes the puzzle ready sounds ready", async ({ page }) => {
  await page.goto("about:blank");                           // a new link needs a new page
  await open(page, "./#b=2&p=3");
  await page.click(".piece .edit");
  await forget(page);
  await page.locator('.piece-grid button[aria-pressed="true"]').last().click();
  await expect(page.locator("#solve.lit")).toHaveCount(1);
  await expect.poll(() => sounds(page)).toEqual(["tick", "note", "note"]);
});

test("painting a region ticks, and the last region clicks into place", async ({ page }) => {
  await page.check('input[name="type"][value="starbattle"]');
  await setSize(page, 2, 2);
  await forget(page);
  await page.getByRole("button", { name: "New region" }).click();
  await page.locator('.cell[data-x="1"][data-y="0"]').click();
  await expect.poll(() => sounds(page)).toContain("click");
  await expect(page.locator("#solve.lit")).toHaveCount(1);
  await forget(page);
  await page.locator('.cell[data-x="1"][data-y="1"]').click();
  await expect.poll(() => sounds(page)).toContain("tick");
  expect(await sounds(page)).not.toContain("click");
});
