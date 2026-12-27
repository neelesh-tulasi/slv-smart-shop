// Owner PWA Service Worker (scoped strictly to /admin/)
// SECURITY RULE: Never cache sensitive admin HTML, billing, payment, credit, or customer data.
const STATIC_CACHE = "slv-owner-static-v3";
const OFFLINE_URL = "/admin/offline";
const SAFE_STATIC_PREFIXES = [
  "/static/css/",
  "/static/images/"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) => cache.addAll([OFFLINE_URL, "/static/css/style.css"]))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== STATIC_CACHE).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);

  // Navigation requests to /admin/: always network no-store, fallback to offline shell only on network failure
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req, { cache: "no-store" }).catch(() => caches.match(OFFLINE_URL))
    );
    return;
  }

  // Never cache admin APIs, billing, payments, or customer data
  if (url.origin !== self.location.origin || !SAFE_STATIC_PREFIXES.some((p) => url.pathname.startsWith(p))) {
    event.respondWith(fetch(req, { cache: "no-store" }));
    return;
  }

  // Safe static assets (CSS, icons, placeholder image): network-first with static fallback
  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res && res.ok) {
          const clone = res.clone();
          caches.open(STATIC_CACHE).then((c) => c.put(req, clone));
        }
        return res;
      })
      .catch(() => caches.match(req))
  );
});
