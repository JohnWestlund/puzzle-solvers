// Download size, load time and how large a puzzle the browser can manage.
//   python tools/build_web.py && python tests/web/limit_cases.py
//   node tests/web/measure.mjs load | limits [file.json [solve-only]]
import { createHash } from "node:crypto";
import { createServer } from "node:http";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { extname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";
import { chromium } from "playwright";

const folder = fileURLToPath(new URL("../../dist/web", import.meta.url));
const TYPES = {
  ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript",
  ".json": "application/json", ".svg": "image/svg+xml", ".txt": "text/plain",
  ".zip": "application/zip", ".gz": "application/gzip", ".wasm": "application/wasm",
};
// what an ordinary web host compresses on the way out
const PACKED = new Set([".html", ".css", ".js", ".mjs", ".json", ".svg", ".txt"]);

const files = readdirSync(folder, { recursive: true })
  .map((name) => join(folder, name)).filter((path) => statSync(path).isFile());

/** A server that compresses text, caches nothing forever and can be slow. */
function serve({ bytesPerSecond = Infinity, delay = 0 } = {}) {
  const sent = { requests: 0, bytes: 0 };
  let free = 0;                       // when the shared line is next idle
  const server = createServer((request, response) => {
    let path = decodeURIComponent(new URL(request.url, "http://x").pathname);
    if (path.endsWith("/")) path += "index.html";
    let body;
    try {
      body = readFileSync(join(folder, path));
    } catch {
      response.writeHead(404).end();
      return;
    }
    const type = extname(path);
    let status = 200;
    const headers = { "Content-Type": TYPES[type] ?? "application/octet-stream" };
    if (PACKED.has(type)) {
      body = gzipSync(body, { level: 6 });
      headers["Content-Encoding"] = "gzip";
    }
    headers["Cache-Control"] = "max-age=600";
    headers.ETag = `"${createHash("sha1").update(body).digest("base64url")}"`;
    if (request.headers["if-none-match"] === headers.ETag) {
      body = Buffer.alloc(0);
      status = 304;
    }
    headers["Content-Length"] = body.length;
    sent.requests += 1;
    sent.bytes += body.length;
    const now = Date.now();
    const start = Math.max(now + delay, free);
    const took = (body.length / bytesPerSecond) * 1000;
    free = start + took;
    setTimeout(() => response.writeHead(status, headers).end(body), start + took - now);
  });
  return new Promise((done) => server.listen(0, "127.0.0.1", () =>
    done({ server, sent, address: `http://127.0.0.1:${server.address().port}/` })));
}

async function load() {
  let raw = 0;
  let packed = 0;
  console.log("file, bytes, bytes on the wire");
  for (const path of files.sort()) {
    const body = readFileSync(path);
    const wire = PACKED.has(extname(path)) ? gzipSync(body, { level: 6 }).length : body.length;
    raw += body.length;
    packed += wire;
    console.log(`  ${relative(folder, path)}, ${body.length}, ${wire}`);
  }
  console.log(`total: ${files.length} files, ${raw} bytes, ${packed} on the wire\n`);

  const browser = await chromium.launch();
  for (const [name, speed] of [["local", {}],
    ["20 Mbit/s, 40 ms", { bytesPerSecond: 2.5e6, delay: 40 }],
    ["5 Mbit/s, 100 ms", { bytesPerSecond: 625e3, delay: 100 }]]) {
    const { server, sent, address } = await serve(speed);
    const page = await (await browser.newContext()).newPage();
    let start = Date.now();
    await page.goto(address);
    await page.locator("#solve:not([disabled])").waitFor({ timeout: 300_000 });
    const ready = (Date.now() - start) / 1000;
    const atReady = sent.bytes;
    await page.getByText("works offline").waitFor({ timeout: 300_000 });
    const stored = (Date.now() - start) / 1000;
    const total = { ...sent };
    start = Date.now();
    await page.reload();
    await page.locator("#solve:not([disabled])").waitFor({ timeout: 300_000 });
    console.log(`${name}: ready ${ready.toFixed(1)} s after ${atReady} bytes; offline copy `
      + `${stored.toFixed(1)} s, ${total.bytes} bytes in ${total.requests} requests; `
      + `next visit ready ${((Date.now() - start) / 1000).toFixed(1)} s, `
      + `${sent.bytes - total.bytes} bytes more`);
    await page.context().close();
    server.close();
  }
  console.log(`Chromium ${browser.version()}`);
  await browser.close();
}

async function limits() {
  const groups = JSON.parse(readFileSync(process.argv[3] ?? new URL("limits.json", import.meta.url)));
  const LIMIT = 60_000;
  const { server, address } = await serve();
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const open = async () => {
    await page.goto(address);
    await page.locator("#solve:not([disabled])").waitFor();
  };
  await open();
  const busy = () => page.locator('#status[data-kind="busy"]').waitFor({ state: "detached", timeout: LIMIT });
  for (const [name, puzzles] of Object.entries(groups)) {
    const solved = [];
    const rated = [];
    let gaveUp = 0;
    for (const { paste } of puzzles) {
      await page.locator("#advanced").evaluate((el) => { el.open = true; });
      await page.fill("#text", paste);
      await page.click("#use-text");
      let start = Date.now();
      await page.click("#solve");
      try {
        await busy();
      } catch {
        gaveUp += 1;
        await page.click("#cancel");
        await page.locator("#solve:not([disabled])").waitFor();
        continue;
      }
      solved.push((Date.now() - start) / 1000);
      start = Date.now();
      if (process.argv[4] === "solve-only") {
        const cancel = page.locator("#cancel");
        if (await cancel.isEnabled()) await cancel.click();
        await page.locator("#solve:not([disabled])").waitFor();
        continue;
      }
      if (await page.locator("#rating").textContent() === "") continue;    // no answer
      if (await page.locator("#rate").isVisible()) await page.click("#rate");
      try {
        await page.locator("#rating", { hasText: /Difficulty: (?!not worked)/ }).waitFor({ timeout: LIMIT });
        rated.push((Date.now() - start) / 1000);
      } catch {
        rated.push(Infinity);
        await page.click("#cancel");
        await page.locator("#solve:not([disabled])").waitFor();
      }
    }
    const show = (times) => {
      if (!times.length) return "-";
      const sorted = [...times].sort((a, b) => a - b);
      const [middle, worst] = [sorted[Math.floor(sorted.length / 2)], sorted.at(-1)];
      return `median ${middle === Infinity ? ">60" : middle.toFixed(1)} s, worst ${worst === Infinity ? ">60" : worst.toFixed(1)} s`;
    };
    console.log(`${name} (${puzzles.length}): solve ${show(solved)}; not solved within 60 s: ${gaveUp}; `
      + `then rating ${show(rated)}`);
  }
  console.log(`Chromium ${browser.version()}`);
  await browser.close();
  server.close();
}

await ({ load, limits })[process.argv[2] ?? "load"]();
