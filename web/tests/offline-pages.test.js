import vm from 'node:vm'
import { expect, it, vi } from 'vitest'
import { offlinePlugin, serviceWorkerSource } from '../build/offline'

function worker() {
  const events = {}
  const cache = { addAll: vi.fn().mockResolvedValue(undefined), put: vi.fn(), match: vi.fn() }
  const caches = {
    open: vi.fn().mockResolvedValue(cache),
    keys: vi.fn().mockResolvedValue([]),
    delete: vi.fn(),
  }
  const fetch = vi.fn()
  const self = {
    addEventListener: (name, handler) => {
      events[name] = handler
    },
    location: { origin: 'https://test.example' },
    skipWaiting: vi.fn(),
    clients: { claim: vi.fn() },
  }
  vm.runInNewContext(serviceWorkerSource(['/assets/app.js'], 'test-version'), {
    self,
    caches,
    fetch,
    URL,
  })
  return { events, cache, caches, fetch }
}

it('API、上传请求和外部附件从不进入离线静态缓存', () => {
  const { events, caches } = worker()
  for (const request of [
    { url: 'https://test.example/api', method: 'GET', mode: 'navigate' },
    { url: 'https://test.example/api/v1/sync/records', method: 'GET' },
    { url: 'https://test.example/api/v1/attachments/image', method: 'POST' },
    { url: 'https://storage.example/private.jpg', method: 'GET' },
    { url: 'https://test.example/health', method: 'GET' },
    { url: 'https://test.example/motion-studio.html', method: 'GET', mode: 'navigate' },
  ]) {
    const respondWith = vi.fn()
    events.fetch({ request, respondWith })
    expect(respondWith).not.toHaveBeenCalled()
  }
  expect(caches.open).not.toHaveBeenCalled()
})

it('断网导航使用已预缓存的应用壳，JS资源可独立从缓存恢复', async () => {
  const { events, cache, fetch } = worker()
  fetch.mockRejectedValue(new Error('offline'))
  const response = { status: 200, body: 'cached page' }
  cache.match.mockResolvedValue(response)
  let result
  events.fetch({
    request: { method: 'GET', url: 'https://test.example/tasks', mode: 'navigate' },
    respondWith: (promise) => {
      result = promise
    },
  })
  expect(await result).toBe(response)
  expect(cache.match).toHaveBeenCalledWith('/index.html')
  events.fetch({
    request: { method: 'GET', url: 'https://test.example/assets/app.js', mode: 'cors' },
    respondWith: (promise) => {
      result = promise
    },
  })
  expect(await result).toBe(response)
  expect(cache.match).toHaveBeenLastCalledWith(
    expect.objectContaining({ url: 'https://test.example/assets/app.js' }),
    { ignoreVary: true },
  )
})

it('直接打开健康和版本地址时，运行状态响应不进入离线应用壳缓存', async () => {
  const { events, cache, caches, fetch } = worker()
  fetch.mockResolvedValue({ ok: true, clone: () => ({ body: 'runtime JSON' }) })
  const handled = []
  for (const path of ['/health', '/health/ready', '/health/version', '/version.json']) {
    events.fetch({
      request: { method: 'GET', url: `https://test.example${path}`, mode: 'navigate' },
      respondWith: (promise) => handled.push(promise),
    })
  }
  await Promise.all(handled)
  expect(cache.put).not.toHaveBeenCalled()
  expect(caches.open).not.toHaveBeenCalled()
})

it('安装预缓存静态资源；激活只清理自己的旧缓存，保留上一版本', async () => {
  const { events, cache, caches } = worker()
  let job
  events.install({
    waitUntil: (promise) => {
      job = promise
    },
  })
  await job
  expect(cache.addAll).toHaveBeenCalledWith(['/index.html', '/assets/app.js'])
  caches.keys.mockResolvedValue([
    'other-app',
    'yanshi-static-old1',
    'yanshi-static-old2',
    'yanshi-static-test-version',
  ])
  events.activate({
    waitUntil: (promise) => {
      job = promise
    },
  })
  await job
  expect(caches.delete).toHaveBeenCalledWith('yanshi-static-old1')
  expect(caches.delete).not.toHaveBeenCalledWith('other-app')
  expect(caches.delete).not.toHaveBeenCalledWith('yanshi-static-old2')
})

it.each(['/favicon.svg', '/assets/app.js', '/posts/42', '/login?redirect=/tasks'])(
  '在线直接打开 %s 不会用当前响应覆盖离线构建的首页',
  async (path) => {
    const { events, cache, fetch } = worker()
    const response = { ok: true, clone: () => ({ body: 'different page' }) }
    fetch.mockResolvedValue(response)
    let result
    events.fetch({
      request: { method: 'GET', url: 'https://test.example' + path, mode: 'navigate' },
      respondWith: (request) => {
        result = request
      },
    })
    expect(await result).toBe(response)
    expect(cache.put).not.toHaveBeenCalled()
    fetch.mockRejectedValue(new Error('offline'))
    const shell = { body: 'original shell' }
    cache.match.mockResolvedValue(shell)
    events.fetch({
      request: { method: 'GET', url: 'https://test.example/tasks', mode: 'navigate' },
      respondWith: (request) => {
        result = request
      },
    })
    expect(await result).toBe(shell)
    expect(cache.match).toHaveBeenLastCalledWith('/index.html')
  },
)

it('只有首页内容变化时仍更新离线缓存版本，旧首页不与新版本混用', () => {
  function build(html) {
    const emitFile = vi.fn()
    offlinePlugin().generateBundle.call(
      { emitFile },
      {},
      {
        'index.html': { source: html },
        'assets/app.js': { code: 'start()' },
      },
    )
    return emitFile.mock.calls[0][0].source
  }
  expect(build('<title>一</title>')).toBe(build('<title>一</title>'))
  expect(build('<title>一</title>')).not.toBe(build('<title>二</title>'))
})
