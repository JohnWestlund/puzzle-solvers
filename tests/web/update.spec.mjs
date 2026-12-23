// Releasing a new version, and two copies of the page on one site. This runs
// its own server, so that it can change what is published.
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "playwright/test";

const folder = process.env.SITE ?? fileURLToPath(new URL("../../dist/web", import.meta.url));
const TYPES = {
  ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript",
  ".json": "application/json", ".svg": "image/svg+xml", ".txt": "text/plain",
};

test("an update reaches visitors, and one copy leaves another's offline files alone", async ({ context, browserName }) => {
  test.setTimeout(180_000);
  let version = 1;
  let down = false;
  // The same build under /a/ and /b/. Files may be reused by the browser for
  // ten minutes without asking, and there is nothing to ask with (no ETag).
  const server = createServer((request, response) => {
    if (down) return request.socket.destroy();
    let path = new URL(request.url, "http://x").pathname.replace(/^\/[ab]\//, "");
    if (path === "" ) path = "index.html";
    let body;
    try {
      body = readFileSync(join(folder, path));
    } catch {
      return response.writeHead(404).end();
    }
    if (version === 2 && path === "index.html") {
      body = String(body).replace("<h1>Puzzle solver</h1>", "<h1>Puzzle solver 2</h1>");
    }
    if (version === 2 && path === "sw.js") {
      body = String(body).replace(/VERSION = "[^"]+"/, 'VERSION = "next"');
    }
    response.writeHead(200, {
      "Content-Type": TYPES[extname(path)] ?? "application/octet-stream",
      "Cache-Control": "max-age=600",
    }).end(body);
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  const site = `http://127.0.0.1:${server.address().port}`;
  const visit = async (path) => {
    const page = await context.newPage();
    await page.goto(site + path);
    await expect(page.locator("#engine")).toContainText("works offline", { timeout: 60_000 });
    return page;
  };
  try {
    await (await visit("/a/")).close();
    await (await visit("/b/")).close();
    down = true;
    await (await visit("/a/")).close();       // still there after /b/ was stored
    down = false;

    version = 2;
    const old = await visit("/a/");
    // The new version waits for this page to close. Only WebKit is let off: it
    // sometimes finds it from the page load itself and has it in charge already,
    // with the old store gone, and then there is nothing left to wait for.
    await old.evaluate(async (early) => {
      const registration = await navigator.serviceWorker.ready;
      await registration.update();
      const inPlace = async () => {
        const mine = (await caches.keys())
          .filter((name) => name.startsWith(`puzzle-solvers ${registration.scope} `));
        return !registration.installing && mine.length === 1 && mine[0].endsWith(" next");
      };
      while (!registration.waiting && !(early && await inPlace())) {
        await new Promise((done) => setTimeout(done, 100));
      }
    }, browserName === "webkit");
    await old.close();                        // the new version takes over now
    await expect(async () => {
      const page = await visit("/a/");
      const heading = await page.locator("h1").textContent();
      await page.close();
      expect(heading).toBe("Puzzle solver 2");
    }).toPass({ timeout: 60_000 });
  } finally {
    server.closeAllConnections();
    server.close();
  }
});
