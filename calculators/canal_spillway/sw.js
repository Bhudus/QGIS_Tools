// Keeps a copy of this page on the phone. The saved copy opens at once; when there is a
// signal, a newer version is fetched in the background and shown the next time.
const CACHE = "canal-spillway";
const FILES = ["./", "index.html", "manifest.webmanifest", "icon-192.png", "icon-512.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE)
    .then(c => c.addAll(FILES.map(f => new Request(f, { cache: "reload" }))))
    .then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET" || !e.request.url.startsWith(self.registration.scope)) return;
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const saved = await cache.match(e.request, { ignoreSearch: true });
    const fresh = fetch(e.request, { cache: "no-cache" }).then(r => {
      if (r.ok) return cache.put(e.request.url.split(/[?#]/)[0], r.clone()).then(() => r);
      return r;
    });
    if (!saved) return fresh;
    e.waitUntil(fresh.catch(() => {}));
    return saved;
  })());
});
