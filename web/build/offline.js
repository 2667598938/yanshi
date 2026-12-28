import { createHash } from 'node:crypto'

export function serviceWorkerSource(files, version) {
  return `const PREFIX = 'yanshi-static-';
const CACHE = PREFIX + ${JSON.stringify(version)};
const ASSETS = ${JSON.stringify([...new Set(['/index.html', ...files])])};
self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const names = (await caches.keys()).filter((name) => name.startsWith(PREFIX));
    for (const name of names.filter((name) => name !== CACHE).slice(0, -1)) await caches.delete(name);
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (url.pathname === '/motion-studio.html' || url.pathname === '/api' || url.pathname.startsWith('/api/') || url.pathname === '/health'
    || url.pathname.startsWith('/health/') || url.pathname === '/version.json') return;
  if (request.mode !== 'navigate' && !ASSETS.includes(url.pathname)) return;
  event.respondWith((async () => {
    try {
      // Only installation writes this build's cache. A navigation may return an image or a different release.
      return await fetch(request);
    } catch (error) {
      const cache = await caches.open(CACHE);
      // Generated same-origin assets are identical even when module requests add an Origin header.
      const cached = request.mode === 'navigate'
        ? await cache.match('/index.html')
        : await cache.match(request, { ignoreVary: true });
      if (cached) return cached;
      throw error;
    }
  })());
});`
}

export function offlinePlugin() {
  return {
    name: 'yanshi-offline-static-pages',
    apply: 'build',
    enforce: 'post',
    generateBundle(_options, bundle) {
      const files = Object.keys(bundle).filter((name) => !name.endsWith('.map')).map((name) => '/' + name)
      const version = createHash('sha256')
        .update(files.join('|'))
        .update(bundle['index.html']?.source ?? '')
        .digest('hex')
        .slice(0, 16)
      this.emitFile({ type: 'asset', fileName: 'sw.js', source: serviceWorkerSource(files, version) })
    },
  }
}
