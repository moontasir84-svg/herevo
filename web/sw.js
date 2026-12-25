/* HerEvo offline support. Keeps the app, its libraries and the country packs on the phone, so HerEvo
   opens fast on a weak signal and still answers (from the reviewed pack, with emergency numbers for safety)
   without one. Personal data is never cached. That used to be a list of addresses to skip, and new ones (groups, passport,
   case files) were forgotten: now everything under /v1/ goes to the network unless it is on the short public list. */
const CACHE = 'herevo-offline-v51';
const SCENARIOS = [['bn', 'BD'], ['en', 'BD'], ['en', 'KE'], ['sw', 'KE'], ['en', 'MX'], ['es', 'MX']].map(([l, c]) => `/v1/scenarios?lang=${l}&country=${c}`);
const PRECACHE = ['/', '/v', '/health', '/v1/packs/BD', '/v1/packs/KE', '/v1/packs/MX', '/lib/qrcode-1.4.4.js', '/samples/samples.json', '/samples/heba.jpg', '/samples/notice.jpg', '/samples/kabin.jpg', ...SCENARIOS];
const PUBLIC_API = ['/v1/packs', '/v1/scenarios', '/v1/contacts', '/v1/pricing'];  // the same for everyone, nothing about her
const isPrivate = (path) => path.startsWith('/telegram') || path === '/health/ai' || (path.startsWith('/v1/') && !PUBLIC_API.some((p) => path === p || path.startsWith(p + '/')));
const NETWORK_WAIT_MS = 4000;  // on a weak signal, show the saved copy instead of a blank page

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(PRECACHE)).catch(() => {}).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()));
});

function save(req, res) {
  if (res && (res.ok || res.type === 'opaque')) {
    const copy = res.clone();
    caches.open(CACHE).then((c) => c.put(req, copy));
  }
  return res;
}

// Fonts and libraries never change at a given address: use the saved copy, download only once.
function cacheFirst(req) {
  return caches.match(req).then((hit) => hit || fetch(req).then((res) => save(req, res)));
}

// The page and the packs: fresh from the network when it answers quickly, else the saved copy at once
// (and the fresh copy is still saved for next time when it arrives).
function networkFirst(req) {
  const network = fetch(req).then((res) => save(req, res));
  // The page itself: always the fresh one when there is any connection, so an update is never hidden behind an old
  // saved copy (the server can take a while to wake). The saved copy is only for when the network fails.
  if (req.mode === 'navigate' && self.navigator.onLine !== false) {
    return network.catch(() => caches.match(req).then((hit) => hit || caches.match('/')));
  }
  const timeout = new Promise((resolve) => setTimeout(resolve, NETWORK_WAIT_MS));
  return Promise.race([network, timeout.then(() => caches.match(req))])
    .then((res) => res || network)
    .catch(() => caches.match(req).then((hit) => hit || (req.mode === 'navigate' ? caches.match('/') : Response.error())));
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET' || req.headers.has('Authorization')) return;
  const url = new URL(req.url);
  const sameOrigin = url.origin === self.location.origin;
  if (sameOrigin && isPrivate(url.pathname)) return;
  if (/(^|\.)(jsdelivr\.net|googleapis\.com|gstatic\.com)$/.test(url.hostname)) {
    event.respondWith(cacheFirst(req));
    return;
  }
  if (sameOrigin && /^\/(sense|lib)\//.test(url.pathname)) {  // our own model, and the QR and map libraries (version in the name)
    event.respondWith(cacheFirst(req));
    return;
  }
  if (sameOrigin && url.pathname.startsWith('/voice/') && url.pathname.endsWith('.mp3')) {  // recorded voice: never changes
    event.respondWith(cacheFirst(req));
    return;
  }
  if (sameOrigin) event.respondWith(networkFirst(req));
});
