// Offline helper for the dinner plan. Network first, so each Sunday's new plan
// shows up straight away; the saved copy is only used when there's no connection.
const CACHE = 'dinner-plan';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET' || new URL(e.request.url).origin !== location.origin) return;
  // Cloudflare version: login, admin and live data always go to the network
  if (/^\/(api\/|login|admin)/.test(new URL(e.request.url).pathname)) return;
  e.respondWith(fetch(e.request, { cache: 'no-cache' }).then(res => {
    if (res.ok && !res.redirected) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
    return res;
  }).catch(() => caches.match(e.request, { ignoreSearch: true })
    .then(hit => hit || caches.match('./index.html'))));
});
