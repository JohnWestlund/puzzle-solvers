import { expect, test as base } from "playwright/test";

/** Every test fails on a script error or a blocked resource. */
export const test = base.extend({
  page: async ({ page }, use) => {
    const problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") problems.push(message.text());
    });
    await use(page);
    expect(problems).toEqual([]);
  },
});
export { expect };

export async function open(page, address = "./") {
  await page.goto(address);
  await expect(page.locator("#solve")).toBeEnabled();
}

/** The command line text is under Advanced, which starts closed. */
export async function advanced(page) {
  if (await page.locator("#advanced").getAttribute("open") === null) {
    await page.click("#advanced > summary");
  }
}

/** Tap a ready-made shape; the 5-square ones are under More shapes. */
export async function addShape(page, name) {
  const shape = page.locator(`button[aria-label="Add ${name}"]`);
  if (!await shape.isVisible()) await page.click("#more-shapes > summary");
  await shape.click();
}

export async function paste(page, text) {
  await advanced(page);
  await page.fill("#text", text);
  await page.click("#use-text");
}

/** Press Solve and wait for the answer and its rating. */
export async function solve(page) {
  await page.click("#solve");
  await finished(page);
}

export async function finished(page) {
  await expect(page.locator("#status")).not.toHaveAttribute("data-kind", "busy");
  await expect(page.locator("#solve")).toBeEnabled();
  await expect(page.locator("#show-all")).toBeHidden();       // the replay is over
}

export const cell = (page, x, y) => page.locator(`#grid .cell[data-x="${x}"][data-y="${y}"]`);

export const kind = (page) => page.locator("#status").getAttribute("data-kind");

export async function setSize(page, width, height) {
  for (const [box, value] of [["#width", width], ["#height", height]]) {
    await page.fill(box, String(value));
    await page.locator(box).dispatchEvent("change");
  }
}

// Two paths that would have to cross, in a side x side square inside a ring of
// walls. No end is on the edge of the grid, so only search can tell, and it
// takes a very long time.
export const hard = (side) => {
  const wall = `-${side + 2}`;
  const rows = [`A,${side - 2},B`, ...Array(side - 2).fill(String(side)), `B,${side - 2},A`];
  return "\\" + [wall, ...rows.map((row) => `-1,${row},-1`), wall].join(".");
};
