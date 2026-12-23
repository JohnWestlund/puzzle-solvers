// The page and the command line give the same answers. cases.json is written
// by cli_answers.py from what the command line printed.
import { readFileSync } from "node:fs";
import { expect, kind, open, paste, solve, test } from "./helpers.mjs";

const cases = JSON.parse(readFileSync(new URL("cases.json", import.meta.url)));

// This compares answers; without the replay it is several minutes quicker.
// juice.spec.mjs tests the replay.
test.use({ reducedMotion: "reduce" });

test(`the same answers as the command line on ${cases.length} puzzles`, async ({ page }) => {
  test.setTimeout(900_000);
  expect(cases.length).toBeGreaterThanOrEqual(100);
  await open(page);
  const differences = [];
  for (const [n, want] of cases.entries()) {
    await paste(page, want.paste);
    await solve(page);
    const got = { status: await kind(page) };
    got.text = got.status === "none" ? "" : (await page.locator("#solution-text").textContent()).trim();
    const rating = await page.locator("#rating").textContent();
    const score = /score ([\d.]+)/.exec(rating);
    got.score = score ? Number(score[1]) : null;
    if (got.status !== want.status || got.text !== want.text
        || (want.score === null) !== (got.score === null)
        || Math.abs((want.score ?? 0) - (got.score ?? 0)) > 0.0051) {
      differences.push({ n, paste: want.paste, want, got });
    }
  }
  expect(differences).toEqual([]);
});
