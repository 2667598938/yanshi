import { beforeEach, it, expect, vi } from 'vitest'
import { http, fetchBlob } from '../src/api/http'
const auth = vi.hoisted(() => ({
  user: { id: 1 },
  accessToken: 'old-token',
  canRefresh: true,
  sessionGeneration: 1,
  tryRefresh: vi.fn(),
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => auth }))
beforeEach(() => {
  auth.user = { id: 1 }
  auth.accessToken = 'old-token'
  auth.sessionGeneration = 1
  auth.tryRefresh.mockReset()
})
it('旧请求收到401前换号，不使用新账号身份重试写请求', async () => {
  let done
  const fetch = vi.fn().mockImplementation(
    () =>
      new Promise((resolve) => {
        done = resolve
      }),
  )
  vi.stubGlobal('fetch', fetch)
  const pending = http.post('/timer/resolve', { keep_id: 'old-record' })
  auth.user = { id: 2 }
  auth.accessToken = 'new-token'
  done(new Response('{}', { status: 401 }))
  await expect(pending).rejects.toThrow('账号已切换')
  expect(fetch).toHaveBeenCalledOnce()
  expect(auth.tryRefresh).not.toHaveBeenCalled()
})
it('刷新等待期间换号，也不重放旧操作', async () => {
  let done
  auth.tryRefresh.mockImplementation(
    () =>
      new Promise((resolve) => {
        done = resolve
      }),
  )
  const fetch = vi.fn().mockResolvedValue(new Response('{}', { status: 401 }))
  vi.stubGlobal('fetch', fetch)
  const pending = http.post('/timer/start', { session_id: 'old-session' })
  for (let i = 0; i < 10 && !done; i++) await new Promise((resolve) => setTimeout(resolve, 0))
  expect(done).toBeTypeOf('function')
  auth.user = { id: 2 }
  done(true)
  await expect(pending).rejects.toThrow('账号已切换')
  expect(fetch).toHaveBeenCalledOnce()
})
it('私图请求不会把旧账号响应交给新账号页面', async () => {
  let done
  vi.stubGlobal(
    'fetch',
    vi.fn().mockImplementation(
      () =>
        new Promise((resolve) => {
          done = resolve
        }),
    ),
  )
  const pending = fetchBlob('/api/v1/attachments/view?key=private')
  auth.user = { id: 2 }
  done(new Response('private-bytes'))
  await expect(pending).rejects.toThrow('账号已切换')
})
it('退出请求保留当前访问凭证，且失败时不在Cookie锁内重新续期', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response('{}', { status: 401 }))
  vi.stubGlobal('fetch', fetch)
  await expect(http.post('/auth/logout', {})).rejects.toMatchObject({ status: 401 })
  expect(fetch).toHaveBeenCalledOnce()
  expect(auth.tryRefresh).not.toHaveBeenCalled()
  expect(fetch.mock.calls[0][1].headers.Authorization).toBe('Bearer old-token')
})

it('同一账号重新登录时，旧会话请求不能使用新凭证重放', async () => {
  let done
  const fetch = vi.fn(
    () =>
      new Promise((resolve) => {
        done = resolve
      }),
  )
  vi.stubGlobal('fetch', fetch)
  const pending = http.post('/timer/start', { session_id: 'old-session' })
  auth.sessionGeneration += 1
  auth.accessToken = 'new-token'
  done(new Response('{}', { status: 401 }))
  await expect(pending).rejects.toThrow('账号已切换')
  expect(fetch).toHaveBeenCalledOnce()
  expect(auth.tryRefresh).not.toHaveBeenCalled()
})

it('在跨标签页凭证锁内再次核对发起退出的身份', async () => {
  const { authApi } = await import('../src/api')
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ code: 0, data: null })))
  vi.stubGlobal('fetch', fetch)
  let acquired
  vi.stubGlobal('navigator', {
    locks: {
      request: vi.fn(
        (_name, task) =>
          new Promise((resolve) => {
            acquired = () => resolve(task())
          }),
      ),
    },
  })
  try {
    const generation = auth.sessionGeneration
    const closing = authApi.logout(() => generation === auth.sessionGeneration)
    auth.sessionGeneration++
    auth.accessToken = 'new-login'
    acquired()
    await closing
    expect(fetch).not.toHaveBeenCalled()
  } finally {
    vi.unstubAllGlobals()
  }
})
