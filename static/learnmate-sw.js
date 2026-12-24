// The network comes first, so a new release reaches people on their next visit. The cache is for offline use.
const CACHE = 'learnmate-shell-v2';
const SHELL = ['/workspace', '/manifest.webmanifest', '/react-build/learnmate.css', '/react-build/learnmate.js', '/assets/learnmate-app-icon.svg'];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE)
    .then(cache => cache.addAll(SHELL.map(path => new Request(path, { cache: 'reload' }))))
    .then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  event.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(key => key.startsWith('learnmate-shell-') && key !== CACHE).map(key => caches.delete(key))))
    .then(() => self.clients.claim()));
});

async function networkFirst(event, key) {
  try {
    const response = await fetch(event.request, { cache: 'no-cache' });
    if (response.ok) {
      const copy = response.clone();
      event.waitUntil(caches.open(CACHE).then(cache => cache.put(key, copy)));
    }
    return response;
  } catch (error) {
    const cached = await caches.match(key);
    if (cached) return cached;
    throw error;
  }
}

self.addEventListener('fetch', event => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  const key = request.mode === 'navigate' && url.pathname.replace(/\/$/, '') === '/workspace' ? '/workspace' : url.pathname;
  if (SHELL.includes(key)) event.respondWith(networkFirst(event, key));
});
