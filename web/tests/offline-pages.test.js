import vm from 'node:vm'
import { expect, it, vi } from 'vitest'
import { serviceWorkerSource } from '../build/offline'

function worker() {
  const events = {}
  const cache = { addAll: vi.fn().mockResolvedValue(undefined), put: vi.fn(), match: vi.fn() }
  const caches = { open: vi.fn().mockResolvedValue(cache), keys: vi.fn().mockResolvedValue([]), delete: vi.fn() }
  const fetch = vi.fn().mockResolvedValue({ ok: false, status: 503 })
  const self = { addEventListener: (name, handler) => { events[name] = handler },
    location: { origin: 'https://test.example' }, skipWaiting: vi.fn(), clients: { claim: vi.fn() } }
  vm.runInNewContext(serviceWorkerSource(['/assets/app.js'], 'test-version'), { self, caches, fetch, URL })
  return { events, cache, caches, fetch }
}

it('API、上传请求和外部附件从不进入离线静态缓存', () => {
  const { events, caches } = worker()
  for (const request of [
    { url: 'https://test.example/api/v1/sync/records', method: 'GET' },
    { url: 'https://test.example/api/v1/attachments/image', method: 'POST' },
    { url: 'https://storage.example/private.jpg', method: 'GET' },
    { url: 'https://test.example/health', method: 'GET' },
    { url: 'https://test.example/health/ready', method: 'GET', mode: 'navigate' },
  ]) {
    const respondWith = vi.fn()
    events.fetch({ request, respondWith })
    expect(respondWith).not.toHaveBeenCalled()
  }
  expect(caches.open).not.toHaveBeenCalled()
})

it.each(['offline', 'removed'])('发布后旧页面仍可读取上一版静态资源（%s），不读取其他应用缓存', async (condition) => {
  const { events, cache, caches, fetch } = worker()
  const previous = { match: vi.fn().mockResolvedValue({ status: 200, body: 'old chunk' }) }
  caches.keys.mockResolvedValue(['other-app', 'yanshi-static-previous', 'yanshi-static-test-version'])
  caches.open.mockImplementation(async name => name === 'yanshi-static-previous' ? previous : cache)
  if (condition === 'offline') fetch.mockRejectedValue(new Error('offline'))
  else fetch.mockResolvedValue({ ok: false, status: 404 })
  const request = { method: 'GET', url: 'https://test.example/assets/previous-hash.js', mode: 'cors' }
  let result
  events.fetch({ request, respondWith: promise => { result = promise } })
  expect(result).toBeDefined()
  expect(await result).toEqual({ status: 200, body: 'old chunk' })
  expect(previous.match).toHaveBeenCalledWith(request)
  expect(caches.open).not.toHaveBeenCalledWith('other-app')
})

it('静态资源 HTTP 故障可使用本版缓存；不存在的资源仍返回原始 404', async () => {
  const { events, cache, fetch } = worker()
  const unavailable = { ok: false, status: 503 }
  fetch.mockResolvedValueOnce(unavailable)
  const cached = { status: 200, body: 'current chunk' }
  cache.match.mockResolvedValueOnce(cached)
  let result
  events.fetch({ request: { method: 'GET', url: 'https://test.example/assets/app.js', mode: 'cors' },
    respondWith: promise => { result = promise } })
  expect(await result).toBe(cached)
  const missing = { ok: false, status: 404 }
  fetch.mockResolvedValueOnce(missing)
  events.fetch({ request: { method: 'GET', url: 'https://test.example/assets/missing.js', mode: 'cors' },
    respondWith: promise => { result = promise } })
  expect(await result).toBe(missing)
})

it.each(['open', 'put'])('缓存 %s 失败不阻断成功的网络响应', async (operation) => {
  const { events, cache, caches, fetch } = worker()
  const response = { ok: true, clone: () => ({ body: 'network chunk' }) }
  fetch.mockResolvedValue(response)
  if (operation === 'open') caches.open.mockRejectedValue(new Error('storage unavailable'))
  else cache.put.mockRejectedValue(new Error('quota exceeded'))
  let result
  events.fetch({ request: { method: 'GET', url: 'https://test.example/assets/app.js', mode: 'cors' },
    respondWith: promise => { result = promise } })
  expect(await result).toBe(response)
})

it('断网导航使用已预缓存的应用壳，JS资源可独立从缓存恢复', async () => {
  const { events, cache, fetch } = worker()
  fetch.mockRejectedValue(new Error('offline'))
  const response = { status: 200, body: 'cached page' }
  cache.match.mockResolvedValue(response)
  let result
  events.fetch({ request: { method: 'GET', url: 'https://test.example/tasks', mode: 'navigate' },
    respondWith: (promise) => { result = promise } })
  expect(await result).toBe(response)
  expect(cache.match).toHaveBeenCalledWith('/index.html')
  events.fetch({ request: { method: 'GET', url: 'https://test.example/assets/app.js', mode: 'cors' },
    respondWith: (promise) => { result = promise } })
  expect(await result).toBe(response)
})

it('安装预缓存静态资源；激活只清理自己的旧缓存，保留上一版本', async () => {
  const { events, cache, caches } = worker()
  let job
  events.install({ waitUntil: (promise) => { job = promise } })
  await job
  expect(cache.addAll).toHaveBeenCalledWith(['/index.html', '/assets/app.js'])
  caches.keys.mockResolvedValue(['other-app', 'yanshi-static-old1', 'yanshi-static-old2', 'yanshi-static-test-version'])
  events.activate({ waitUntil: (promise) => { job = promise } })
  await job
  expect(caches.delete).toHaveBeenCalledWith('yanshi-static-old1')
  expect(caches.delete).not.toHaveBeenCalledWith('other-app')
  expect(caches.delete).not.toHaveBeenCalledWith('yanshi-static-old2')
})
