// Keeps a copy of the page's own files, so that it works without a connection.
// tools/build_web.py fills in the version, and the list of files with their
// hashes; pages have none, and name their release instead.
const VERSION = "__VERSION__";
const FILES = __FILES__;
// Each copy of the page on a site keeps its own store.
const PREFIX = `puzzle-solvers ${self.registration.scope} `;
const CACHE = PREFIX + VERSION;

// Stores one file, or throws if what arrived is not this release's (a
// half-finished upload, a stale copy on the way).
async function store(cache, file, integrity) {
  // "no-cache" asks the server, so that an update is never filled with old files
  // from the browser's own cache.
  const response = await fetch(file, { cache: "no-cache", integrity });
  if (!response.ok) throw new Error(`could not store ${file} (${response.status})`);
  if (!integrity && !(await response.clone().text()).includes(VERSION)) {
    throw new Error(`${file} is from another release`);
  }
  // Some servers redirect index.html to its folder, and a redirected reply
  // cannot answer a page load: store a plain copy of it.
  await cache.put(file,
    response.redirected ? new Response(response.body, response) : response);
}

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const existed = await caches.has(CACHE);
    const cache = await caches.open(CACHE);
    const results = await Promise.allSettled(
      Object.entries(FILES).map(([file, integrity]) => store(cache, file, integrity)));
    const failed = results.find((result) => result.status === "rejected");
    if (!failed) return;
    // The last release stays in charge, and this is tried again on a later
    // visit. Nothing half-stored is left behind.
    if (!existed) await caches.delete(CACHE);
    console.warn("The page could not be stored for offline use:", failed.reason);
    throw failed.reason;
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith(PREFIX) && name !== CACHE) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

// Files of this version come from the copy; anything else from the network.
self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET" || new URL(request.url).origin !== location.origin) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const stored = await cache.match(request, { ignoreSearch: true, ignoreVary: true });
    return stored ?? fetch(request);
  })());
});
