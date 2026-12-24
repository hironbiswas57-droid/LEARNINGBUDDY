// Pages come from the network first, so a new release reaches people on their next visit. The copies are for offline use.
// Built files have a new name whenever they change, so a stored copy is always right.
const CACHE = 'learnmate-workspace-v3';
const PAGE = '/workspace';
const EXTRAS = ['/manifest.webmanifest', '/assets/learnmate-app-icon.svg'];
const KEEP = 120;
const lasting = path => path.startsWith('/react-build/assets/') || path.startsWith('/assets/fonts/');

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    const page = await fetch(PAGE, { cache: 'reload' });
    if (!page.ok) throw new Error('The workspace could not be stored.');
    const files = [...(await page.clone().text()).matchAll(/(?:src|href)="(\/(?:react-build|assets)\/[^"]+)"/g)].map(match => match[1]);
    await cache.addAll([...new Set([...files, ...EXTRAS])]);
    await cache.put(PAGE, page);
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter(name => name.startsWith('learnmate-') && name !== CACHE).map(name => caches.delete(name)));
    await self.clients.claim();
  })());
});

async function store(key, response) {
  const cache = await caches.open(CACHE);
  await cache.put(key, response);
  // Files from old releases are dropped, oldest first.
  const built = (await cache.keys()).filter(request => new URL(request.url).pathname.startsWith('/react-build/assets/'));
  await Promise.all(built.slice(0, Math.max(0, built.length - KEEP)).map(request => cache.delete(request)));
}

async function networkFirst(event, key) {
  try {
    const response = await fetch(event.request);
    if (response.ok) event.waitUntil(store(key, response.clone()));
    return response;
  } catch (error) {
    const saved = await caches.match(key);
    if (saved) return saved;
    throw error;
  }
}

async function savedFirst(event) {
  const saved = await caches.match(event.request);
  if (saved) return saved;
  const response = await fetch(event.request);
  if (response.ok) event.waitUntil(store(event.request, response.clone()));
  return response;
}

self.addEventListener('fetch', event => {
  const { request } = event;
  const { origin, pathname } = new URL(request.url);
  if (request.method !== 'GET' || origin !== self.location.origin) return;
  if (request.mode === 'navigate') { if (pathname === PAGE || pathname.startsWith(`${PAGE}/`)) event.respondWith(networkFirst(event, PAGE)); }
  else if (lasting(pathname)) event.respondWith(savedFirst(event));
  else if (EXTRAS.includes(pathname)) event.respondWith(networkFirst(event, pathname));
});
