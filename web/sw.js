// Keeps a copy of the page's own files, so that it works without a connection.
// tools/build_web.py fills in the version, and the list of files with their hashes.
const VERSION = "__VERSION__";
const FILES = __FILES__;
// Each copy of the page on a site keeps its own store.
const PREFIX = `puzzle-solvers ${self.registration.scope} `;
const CACHE = PREFIX + VERSION;

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await Promise.all(Object.entries(FILES).map(async ([file, integrity]) => {
      // "no-cache" asks the server, so that an update is never filled with old
      // files from the browser's own cache. "integrity" refuses a file that is
      // not this release's (a half-finished upload, a stale copy on the way):
      // the install fails, the last release stays, and it is tried again later.
      const response = await fetch(file, { cache: "no-cache", integrity });
      if (!response.ok) throw new Error(`could not store ${file} (${response.status})`);
      // Some servers redirect index.html to its folder, and a redirected reply
      // cannot answer a page load: store a plain copy of it.
      await cache.put(file,
        response.redirected ? new Response(response.body, response) : response);
    }));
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
