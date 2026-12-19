// 日光研究秘密基地 Service Worker V57：離線快取＋自動更新
// index/導航 network-first（線上新版立刻拿到，離線才用快取）、
// version.json network-only（永遠不快取，版本比對才準）、
// 其他資源 stale-while-revalidate（先給快取、背景更新）。
const CACHE = 'sunlight-v57';
const ASSETS = ['./', './index.html', './manifest.webmanifest',
  './icon-192.png', './icon-512.png'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE)
    .then(c => Promise.all(ASSETS.map(u => c.add(u).catch(() => {}))))
    .then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k !== CACHE)
      .map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('message', e => {
  if (e.data && e.data.type === 'SKIP_WAITING') self.skipWaiting();
});
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  if (url.pathname.endsWith('version.json')) {
    e.respondWith(fetch(e.request.url, { cache: 'no-store' }));
    return;
  }
  const isNav = e.request.mode === 'navigate'
    || url.pathname.endsWith('/') || url.pathname.endsWith('index.html');
  if (isNav) {
    e.respondWith(fetch(e.request).then(r => {
      if (r.ok && url.origin === self.location.origin) {
        const copy = r.clone();
        caches.open(CACHE).then(c => c.put('./index.html', copy));
      }
      return r;
    }).catch(() => caches.match('./index.html')
      .then(m => m || caches.match(e.request))));
    return;
  }
  // stale-while-revalidate
  e.respondWith(caches.match(e.request).then(cached => {
    const network = fetch(e.request).then(r => {
      if (r.ok && url.origin === self.location.origin) {
        const copy = r.clone();
        caches.open(CACHE).then(c => c.put(e.request, copy));
      }
      return r;
    }).catch(() => cached);
    e.waitUntil(network.catch(() => {}));
    return cached || network;
  }));
});
