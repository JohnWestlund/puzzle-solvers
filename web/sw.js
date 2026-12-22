// Keeps a copy of the page's own files, so that it works without a connection.
// tools/build_web.py fills in the version and the list of files.
const VERSION = "__VERSION__";
const FILES = __FILES__;
const CACHE = `puzzle-solvers-${VERSION}`;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(FILES)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith("puzzle-solvers-") && name !== CACHE) await caches.delete(name);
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
    const stored = await cache.match(request, { ignoreSearch: true });
    return stored ?? fetch(request);
  })());
});
