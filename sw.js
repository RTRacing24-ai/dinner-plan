// Offline helper for the dinner plan. Network first, so each Sunday's new plan
// shows up straight away; the saved copy is only used when there's no connection.
const CACHE = 'dinner-plan';
self.addEventListener('install', () => self.skipWaiting());
// Saved copies are kept without the ?t=… part, so there is one (the newest) per file; old extra copies are removed
self.addEventListener('activate', e => e.waitUntil(caches.open(CACHE)
  .then(c => c.keys().then(ks => Promise.all(ks.filter(r => new URL(r.url).search).map(r => c.delete(r)))))
  .catch(() => {}).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET' || new URL(e.request.url).origin !== location.origin) return;
  // Cloudflare version: login, admin and live data always go to the network
  if (/^\/(api\/|login|admin)/.test(new URL(e.request.url).pathname)) return;
  e.respondWith(fetch(e.request, { cache: 'no-cache' }).then(res => {
    if (res.ok && !res.redirected) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(new URL(e.request.url).origin + new URL(e.request.url).pathname, copy)); }
    return res;
  }).catch(() => caches.match(e.request, { ignoreSearch: true })
    .then(hit => hit || caches.match('./index.html'))));
});

// Phone notifications (Cloudflare version): "Næste uges madplan er klar" and messages from Administration
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (x) { d = { body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(d.title || 'Familiens madplan', { body: d.body || '', icon: 'icons/icon-192.png?v=2', badge: 'icons/icon-192.png?v=2', data: { url: d.url || '/' }, tag: d.url || 'madplan' }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || '/', self.location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(list => {
    for (const c of list) if (c.url.startsWith(self.location.origin) && 'navigate' in c) return c.navigate(url).then(w => w && w.focus());
    return self.clients.openWindow(url);
  }));
});
