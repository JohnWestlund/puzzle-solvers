// Releasing a new version, and two copies of the page on one site. This runs
// its own server, so that it can change what is published.
import { createHash } from "node:crypto";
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

const hash = (body) => `sha256-${createHash("sha256").update(body).digest("base64")}`;
// The next release: its pages say so and have a new heading, and so does sw.js.
const nextPage = (body) => String(body)
  .replace(/name="release" content="[^"]+"/, 'name="release" content="next"')
  .replace("<h1>Puzzle solver</h1>", "<h1>Puzzle solver 2</h1>");
const released = (worker) => String(worker).replace(/VERSION = "[^"]+"/, 'VERSION = "next"');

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
    // Like many hosts, this one adds something of its own to a page.
    if (version === 2 && path.endsWith(".html")) {
      body = `${nextPage(body)}<!-- added by the host -->`;
    }
    if (version === 2 && path === "sw.js") body = released(body);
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

test("a half-uploaded release is not stored, and the old one stays whole", async ({ context }) => {
  test.setTimeout(180_000);
  let version = 1;
  let uploaded = false;                       // has the new app.js arrived?
  let down = false;
  let fetched = 0;                            // requests for the new app.js
  const server = createServer((request, response) => {
    if (down) return request.socket.destroy();
    const path = new URL(request.url, "http://x").pathname.slice(1) || "index.html";
    let body;
    try {
      body = readFileSync(join(folder, path));
    } catch {
      return response.writeHead(404).end();
    }
    const app = readFileSync(join(folder, "app.js"));
    const next = Buffer.concat([app, Buffer.from("\n// release 2\n")]);
    if (version === 2 && path.endsWith(".html")) body = nextPage(body);
    if (version === 2 && path === "sw.js") {
      body = released(body).replaceAll(hash(app), hash(next));
    }
    if (version === 2 && path === "app.js") {
      fetched += 1;
      if (uploaded) body = next;
    }
    response.writeHead(200, {
      "Content-Type": TYPES[extname(path)] ?? "application/octet-stream",
      "Cache-Control": "no-cache",
    }).end(body);
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  const site = `http://127.0.0.1:${server.address().port}/`;
  const open = async () => {
    const page = await context.newPage();
    await page.goto(site);
    await expect(page.locator("#engine")).toContainText("works offline", { timeout: 60_000 });
    return page;
  };
  const stores = (page) => page.evaluate(async () => (await caches.keys()).sort());
  try {
    await (await open()).close();
    version = 2;
    const page = await open();
    await page.evaluate(async () => {
      const registration = await navigator.serviceWorker.ready;
      await registration.update().catch(() => {});
      // the install has to run and fail: nothing waiting, nothing installing
      await new Promise((done) => setTimeout(done, 3000));
      while (registration.installing) await new Promise((done) => setTimeout(done, 100));
      if (registration.waiting) throw new Error("the mixed release was stored");
    });
    expect(fetched).toBeGreaterThan(0);
    expect((await stores(page)).filter((name) => name.endsWith(" next"))).toEqual([]);
    await page.close();
    down = true;                              // what is stored is all there is
    const offline = await open();
    await expect(offline.locator("h1")).toHaveText("Puzzle solver");
    await offline.close();
    down = false;

    uploaded = true;                          // the upload finishes
    await expect(async () => {
      const again = await open();
      await again.evaluate(async () => (await navigator.serviceWorker.ready).update());
      await again.waitForTimeout(2000);
      await again.close();
      const last = await open();
      const title = await last.locator("h1").textContent();
      const names = await stores(last);
      await last.close();
      expect(title).toBe("Puzzle solver 2");
      expect(names.some((name) => name.endsWith(" next"))).toBe(true);
    }).toPass({ timeout: 90_000 });
  } finally {
    server.closeAllConnections();
    server.close();
  }
});
