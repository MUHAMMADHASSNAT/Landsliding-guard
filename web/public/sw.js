// Service worker: offline use in the hills (weak signal) + web-push alerts.
// - pages and app code: saved after the first visit, so the app opens offline
// - public map data (/api/segments lite, rule, reports, today, history, status): network first,
//   the last saved copy when offline (the page always shows its data time)
// - map tiles: only tiles the user has already looked at, at most MAX_TILES (no bulk download)
// - logins, admin and anything that is not GET are never cached
// Push alert text always carries the disclaimer (added server-side).
const VERSION = "lsg-v2";
const SHELL = `${VERSION}-shell`;
const DATA = `${VERSION}-data`;
const TILES = `${VERSION}-tiles`;
const MAX_TILES = 300;
const PAGES = ["/", "/route", "/today", "/dashboard", "/report", "/alerts", "/about", "/manifest.webmanifest",
  "/vendor/maplibre-gl-worker.mjs", "/icon-192.png"];
const PUBLIC_API = [/^\/api\/segments\?lite=true$/, /^\/api\/rule$/, /^\/api\/reports\/public$/, /^\/api\/today$/,
  /^\/api\/history(\?.*)?$/, /^\/api\/status$/];
const TILE_HOSTS = ["tile.openstreetmap.org", "tiles.maps.eox.at"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(PAGES)).catch(() => undefined).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => !k.startsWith(VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function networkFirst(req, cacheName) {
  const cache = await caches.open(cacheName);
  try {
    const res = await fetch(req);
    if (res.ok) cache.put(req, res.clone());
    return res;
  } catch (e) {
    const hit = await cache.match(req);
    if (hit) return hit;
    if (req.mode === "navigate") {
      const home = await caches.match("/");
      if (home) return home;
    }
    throw e;
  }
}

async function cacheFirst(req, cacheName, limit) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok || res.type === "opaque") {
    await cache.put(req, res.clone());
    if (limit) {
      const keys = await cache.keys();
      for (const k of keys.slice(0, Math.max(0, keys.length - limit))) await cache.delete(k);
    }
  }
  return res;
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (TILE_HOSTS.includes(url.hostname)) {
    event.respondWith(cacheFirst(req, TILES, MAX_TILES));
    return;
  }
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) {
    if (PUBLIC_API.some((r) => r.test(url.pathname + url.search))) event.respondWith(networkFirst(req, DATA));
    return; // auth, admin, labelling, uploads: never cached
  }
  if (url.pathname.startsWith("/_next/static/")) {
    event.respondWith(cacheFirst(req, SHELL)); // content-hashed files never change
    return;
  }
  if (req.mode === "navigate" || PAGES.includes(url.pathname)) event.respondWith(networkFirst(req, SHELL));
});

self.addEventListener("push", (event) => {
  let d = { title: "LandslideGuard Murree", body: "" };
  try {
    d = event.data.json();
  } catch (e) {
    d.body = event.data ? event.data.text() : "";
  }
  event.waitUntil(self.registration.showNotification(d.title, { body: d.body, tag: "lsg-alert", icon: "/icon-192.png" }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(clients.openWindow("/alerts"));
});
