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
// The next release: a new heading in the page, which travels inside sw.js.
const nextPage = (body, name = "2") => String(body)
  .replaceAll("<h1>Puzzle solver</h1>", `<h1>Puzzle solver ${name}</h1>`);
const released = (worker, name = "2") => nextPage(worker, name)
  .replace(/VERSION = "[^"]+"/, `VERSION = "next${name}"`);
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
    // The host's copy of the new pages is cut short, as by an upload caught half
    // way. Visitors with the page stored must never be shown it.
    if (version === 2 && path.endsWith(".html")) body = nextPage(body).slice(0, 600);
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
        return !registration.installing && mine.length === 1 && mine[0].endsWith(" next2");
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
    down = true;                              // the licences page is stored too
    const licences = await context.newPage();
    await licences.goto(`${site}/a/licences/index.html`);
    await expect(licences.locator("h1")).toHaveText("Licences");
    await licences.close();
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
    expect((await stores(page)).filter((name) => name.endsWith(" next2"))).toEqual([]);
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
      expect(names.some((name) => name.endsWith(" next2"))).toBe(true);
    }).toPass({ timeout: 90_000 });
  } finally {
    server.closeAllConnections();
    server.close();
  }
});

test("a release still being stored keeps its store when the one before takes over", async ({ context, browserName }) => {
  // WebKit and Firefox hand over in their own time; the worker's code is the same.
  test.skip(browserName !== "chromium", "needs the handover to happen on cue");
  test.setTimeout(180_000);
  let release = "";                           // "", then "b", then "c"
  let hold = false;                           // keep release c's app.js waiting
  const held = [];
  let down = false;
  const server = createServer((request, response) => {
    if (down) return request.socket.destroy();
    const path = new URL(request.url, "http://x").pathname.slice(1) || "index.html";
    let body;
    try {
      body = readFileSync(join(folder, path));
    } catch {
      return response.writeHead(404).end();
    }
    if (release && path === "sw.js") body = released(body, release);
    const send = () => response.writeHead(200, {
      "Content-Type": TYPES[extname(path)] ?? "application/octet-stream",
      "Cache-Control": "no-store",
    }).end(body);
    if (hold && path === "app.js") held.push(send);
    else send();
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  const site = `http://127.0.0.1:${server.address().port}/`;
  const open = async () => {
    const page = await context.newPage();
    await page.goto(site);
    await expect(page.locator("#engine")).toContainText("works offline", { timeout: 60_000 });
    return page;
  };
  const update = (page, until) => page.evaluate(async (state) => {
    const registration = await navigator.serviceWorker.ready;
    registration.update().catch(() => {});
    while (!registration[state]) await new Promise((done) => setTimeout(done, 100));
  }, until);
  try {
    await (await open()).close();
    const page = await open();                // held open by release a
    release = "b";
    await update(page, "waiting");
    release = "c";
    hold = true;
    await update(page, "installing");
    await expect.poll(() => held.length).toBeGreaterThan(0);
    await page.close();                       // b takes over while c is half stored
    await new Promise((done) => setTimeout(done, 2000));
    hold = false;
    held.splice(0).forEach((send) => send());
    await expect(async () => {
      const again = await open();
      const title = await again.locator("h1").textContent();
      await again.close();
      expect(title).toBe("Puzzle solver c");
    }).toPass({ timeout: 60_000 });
    down = true;                              // and all of c is there
    const offline = await open();
    await expect(offline.locator("h1")).toHaveText("Puzzle solver c");
    await expect(offline.locator("#solve")).toBeEnabled({ timeout: 60_000 });
    await offline.close();
  } finally {
    server.closeAllConnections();
    server.close();
  }
});

test("a lost store is filled again, and its pages never dress another release", async ({ context }) => {
  test.setTimeout(180_000);
  let moved = false;                          // has the host new pages and scripts?
  let down = false;
  const server = createServer((request, response) => {
    if (down) return request.socket.destroy();
    const path = new URL(request.url, "http://x").pathname.slice(1) || "index.html";
    let body;
    try {
      body = readFileSync(join(folder, path));
    } catch {
      return response.writeHead(404).end();
    }
    if (moved && path.endsWith(".html")) body = nextPage(body);
    // A release that can never be stored: app.js is not what its sw.js says.
    if (moved && path === "sw.js") body = released(body);
    if (moved && path === "app.js") body = Buffer.concat([body, Buffer.from("\n// 2\n")]);
    response.writeHead(200, {
      "Content-Type": TYPES[extname(path)] ?? "application/octet-stream",
      "Cache-Control": "no-cache",
    }).end(body);
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  const site = `http://127.0.0.1:${server.address().port}/`;
  const empty = (page) => page.evaluate(async () => {
    for (const name of await caches.keys()) await caches.delete(name);
  });
  const stored = (page) => page.evaluate(async () => {
    let files = 0;
    for (const name of await caches.keys()) files += (await (await caches.open(name)).keys()).length;
    return files;
  });
  try {
    const first = await context.newPage();
    await first.goto(site);
    await expect(first.locator("#engine")).toContainText("works offline", { timeout: 60_000 });
    const all = await stored(first);
    await empty(first);                       // "clear data", or another app
    await first.close();
    const again = await context.newPage();
    await again.goto(site);                   // from the host, and fills the store
    await expect.poll(() => stored(again), { timeout: 60_000 }).toBe(all);
    await again.close();
    down = true;
    const offline = await context.newPage();
    await offline.goto(site);
    await expect(offline.locator("#solve")).toBeEnabled({ timeout: 60_000 });
    down = false;

    await empty(offline);
    await offline.close();
    moved = true;
    for (let visit = 0; visit < 3; visit += 1) {
      const page = await context.newPage();
      // WebKit can fail the first load after a server has cut its connections,
      // without sending anything; it does so with no service worker too.
      await page.goto(site).catch((error) => {
        if (!error.message.includes("WebKit encountered an internal error")) throw error;
        return page.goto(site);
      });
      await expect(page.locator("h1")).toHaveText("Puzzle solver 2");
      await expect(page.locator("#engine")).toContainText("Solver ready", { timeout: 60_000 });
      await page.waitForTimeout(3000);        // time for any refill to give up
      await expect(page.locator("#engine")).not.toContainText("works offline");
      await page.close();
    }
  } finally {
    server.closeAllConnections();
    server.close();
  }
});

test("\"works offline\" waits until a lost store is whole again", async ({ context }) => {
  test.setTimeout(180_000);
  let hold = false;
  const held = [];
  const server = createServer((request, response) => {
    const path = new URL(request.url, "http://x").pathname.slice(1) || "index.html";
    let body;
    try {
      body = readFileSync(join(folder, path));
    } catch {
      return response.writeHead(404).end();
    }
    const send = () => response.writeHead(200, {
      "Content-Type": TYPES[extname(path)] ?? "application/octet-stream",
      "Cache-Control": "no-cache",
    }).end(body);
    // A file that only the offline copy asks for, held back as if slow.
    if (hold && path === "licences/zstd.txt") held.push(send);
    else send();
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  const site = `http://127.0.0.1:${server.address().port}/`;
  const stored = (page) => page.evaluate(async () => {
    let files = 0;
    for (const name of await caches.keys()) files += (await (await caches.open(name)).keys()).length;
    return files;
  });
  try {
    const first = await context.newPage();
    await first.goto(site);
    await expect(first.locator("#engine")).toContainText("works offline", { timeout: 60_000 });
    const all = await stored(first);
    await first.evaluate(async () => {
      for (const name of await caches.keys()) await caches.delete(name);
    });
    await first.close();

    hold = true;
    const again = await context.newPage();
    await again.goto(site);
    await expect(again.locator("#engine")).toContainText("Solver ready", { timeout: 60_000 });
    await expect.poll(() => stored(again), { timeout: 60_000 }).toBe(all - 1);
    await again.waitForTimeout(2000);
    await expect(again.locator("#engine")).not.toContainText("works offline");
    hold = false;
    held.splice(0).forEach((send) => send());
    await expect(again.locator("#engine")).toContainText("works offline", { timeout: 60_000 });
  } finally {
    server.closeAllConnections();
    server.close();
  }
});
