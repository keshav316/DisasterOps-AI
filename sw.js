// The offline cache contains only the shared UI shell. Private requests use the network.
// Bump CACHE whenever the shell changes so old copies are removed.
const CACHE = "disasterops-shell-v3";
const SHELL = ["/", "/app.js", "/styles.css"];

self.addEventListener("install", event => {
  // cache: "reload" skips the browser's HTTP cache so the newest files are stored.
  event.waitUntil(caches.open(CACHE)
    .then(cache => cache.addAll(SHELL.map(url => new Request(url, { cache: "reload" }))))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(
    keys.filter(key => key.startsWith("disasterops-") && key !== CACHE).map(key => caches.delete(key)),
  )).then(() => self.clients.claim()));
});

self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin ||
      url.search || !SHELL.includes(url.pathname)) return;
  // Network first: online users always get the latest version (revalidated with
  // the server), and the cached copy is used only when the network fails.
  event.respondWith(
    fetch(request, { cache: "no-cache" }).then(response => {
      if (response.ok) {
        const copy = response.clone();
        caches.open(CACHE).then(cache => cache.put(request, copy)).catch(() => {});
      }
      return response;
    }).catch(async () => (await caches.match(request, { cacheName: CACHE })) || Response.error()),
  );
});
