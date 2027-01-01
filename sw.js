// Keep the app and verified data separate. An app upgrade must not clear the user's archives.
const base = self.registration.scope;
const shellPrefix = 'nba-shell:' + base + ':';
const shell = shellPrefix + '2.7.0';
const dataCache = 'nba-data:' + base;
const local = name => new URL(name, base).href;
const index = local('index.html');
const current = local('nba-data.json');
const assets = ['manifest.json', 'icon.svg', 'icon-192.png', 'icon-512.png'].map(local);

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(shell);
    await cache.addAll([index, ...assets].map(url => new Request(url, {cache:'reload'})));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter(n => n.startsWith(shellPrefix) && n !== shell).map(n => caches.delete(n)));
    await self.clients.claim();
  })());
});

async function network(url, timeout) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(url, {signal:controller.signal, cache:'no-cache'});
    if (!response.ok || response.redirected) throw new Error('HTTP ' + response.status);
    return response;
  } finally {
    clearTimeout(timer);
  }
}

async function navigation(request) {
  const cache = await caches.open(shell);
  const saved = await cache.match(index);
  try {
    const page = await network(request, saved ? 3000 : 12000);
    if (!page.headers.get('content-type')?.includes('text/html')) throw new Error('HTML bekleniyordu');
    const copy = page.clone();
    if ((await copy.text()).includes('id="main"')) {
      try { await cache.put(index, page.clone()); } catch {}
      return page;
    }
  } catch {}
  return saved || Response.error();
}

async function latest(request) {
  try {
    return await network(request, 6500);
  } catch {
    // The page only stores snapshots that passed validation.
    const saved = await (await caches.open(dataCache)).match(current);
    if (!saved) return Response.error();
    return new Response(saved.body, {headers:{'Content-Type':'application/json','X-NBA-Cache':'1'}});
  }
}

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  url.search = '';
  url.hash = '';
  if (request.mode === 'navigate' && (url.href === base || url.href === index)) {
    event.respondWith(navigation(request));
  } else if (url.href === current) {
    event.respondWith(latest(request));
  } else if (assets.includes(url.href)) {
    event.respondWith(caches.open(shell).then(async cache => (await cache.match(url.href)) || fetch(request)));
  }
  // Live scores, third-party resources and other GitHub Pages projects are never intercepted.
});
