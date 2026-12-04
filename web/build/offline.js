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
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/') || url.pathname === '/health' || url.pathname.startsWith('/health/')) return;
  const isAsset = url.pathname.startsWith('/assets/');
  if (request.mode !== 'navigate' && !ASSETS.includes(url.pathname) && !isAsset) return;
  event.respondWith((async () => {
    let cache;
    try { cache = await caches.open(CACHE); }
    catch { return fetch(request); }
    const key = request.mode === 'navigate' ? '/index.html' : request;
    let response, networkError;
    try {
      response = await fetch(request);
      if (response.ok) {
        // CacheStorage 不可写不能把成功的联网请求变成页面加载失败。
        if (request.mode === 'navigate' || ASSETS.includes(url.pathname)) {
          try { await cache.put(key, response.clone()); } catch {}
        }
        return response;
      }
    } catch (error) { networkError = error; }
    try {
      const cached = await cache.match(key);
      if (cached) return cached;
      // 新 worker 接管后，旧页面仍可能懒加载上一版的带哈希资源。
      // 只查本应用保留的静态缓存，不向 API、私图或其他应用缓存降级。
      if (isAsset) {
        const previous = (await caches.keys()).filter(name => name.startsWith(PREFIX) && name !== CACHE).reverse();
        for (const name of previous) {
          const old = await (await caches.open(name)).match(request);
          if (old) return old;
        }
      }
    } catch {}
    if (response) return response;
    throw networkError;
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
      const version = createHash('sha256').update(files.join('|')).digest('hex').slice(0, 16)
      this.emitFile({ type: 'asset', fileName: 'sw.js', source: serviceWorkerSource(files, version) })
    },
  }
}
