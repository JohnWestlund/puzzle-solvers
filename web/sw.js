// Keeps a copy of the page's own files, so that it works without a connection.
// tools/build_web.py fills in the version, the files with their hashes, and the
// pages themselves. A copy of the pages travels in this file, so no visitor is
// left with a page that was half uploaded or altered on the way.
const VERSION = "__VERSION__";
const FILES = __FILES__;
const PAGES = __PAGES__;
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
  // A redirected reply cannot answer for a script: store a plain copy of it.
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
    // visit. A store this attempt made is not left half filled.
    if (!existed) await caches.delete(CACHE);
    console.warn("The page could not be stored for offline use:", failed.reason);
    throw failed.reason;
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      // Not while a newer release is filling its store, or waiting with a full
      // one: that release will clear up when its turn comes.
      if (self.registration.installing || self.registration.waiting) break;
      if (name.startsWith(PREFIX) && name !== CACHE) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

// Pages and files of this version come from here; anything else from the network.
self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== location.origin) return;
  event.respondWith((async () => {
    const folder = new URL(self.registration.scope).pathname;
    const name = url.pathname.startsWith(folder) ? url.pathname.slice(folder.length) : null;
    // Only with the files still stored: were they gone, the files would come from
    // the network, and the pages have to come from the same release.
    if (name !== null && Object.hasOwn(PAGES, name) && await caches.has(CACHE)) {
      return new Response(PAGES[name], {
        headers: { "Content-Type": "text/html; charset=utf-8" },
      });
    }
    const cache = await caches.open(CACHE);
    const stored = await cache.match(request, { ignoreSearch: true, ignoreVary: true });
    return stored ?? fetch(request);
  })());
});
