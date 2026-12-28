import { it, expect, vi } from 'vitest'
import { useAuthStore } from '../src/features/account/stores/auth'
import { authApi } from '../src/api'
vi.mock('../src/api', () => ({ authApi: { refresh: vi.fn() } }))
it('会话明确过期时清除缓存身份，不能以昵称缓存绕过登录页', async () => {
  const auth = useAuthStore()
  auth.user = { id: 7, nickname: '缓存账号' }
  auth.persist()
  authApi.refresh.mockRejectedValueOnce({ status: 401 })
  expect(await auth.restore()).toBe(false)
  expect(auth.isLoggedIn).toBe(false)
  expect(localStorage.getItem('yanshi:session')).toBeNull()
})
it('已登录账号断网时保留本人离线身份及学习能力', async () => {
  const auth = useAuthStore()
  auth.user = { id: 7 }
  authApi.refresh.mockRejectedValueOnce(new TypeError('offline'))
  expect(await auth.restore()).toBe(false)
  expect(auth.user.id).toBe(7)
})
it('没有本机用户缓存但Cookie有效时，先恢复真实账号再判断路由', async () => {
  const auth = useAuthStore()
  auth.user = null
  authApi.refresh.mockResolvedValueOnce({
    access_token: 'test-access',
    user: { id: 9, nickname: '恢复账号' },
  })
  expect(await auth.restore()).toBe(true)
  expect(auth.isLoggedIn).toBe(true)
  expect(auth.user.id).toBe(9)
})

it('启动刷新被限流时保留本人缓存，下一次可以继续恢复', async () => {
  const auth = useAuthStore()
  auth.setUser({ id: 7 })
  authApi.refresh.mockRejectedValueOnce({ status: 429 })
  expect(await auth.restore()).toBe(false)
  expect(JSON.parse(localStorage.getItem('yanshi:session')).id).toBe(7)
  authApi.refresh.mockResolvedValueOnce({ access_token: 'retry', user: { id: 7 } })
  expect(await auth.restore()).toBe(true)
  expect(auth.accessToken).toBe('retry')
})

it('新登录完成之后，过期的启动响应不能清除新身份', async () => {
  const auth = useAuthStore()
  const pending = Promise.withResolvers()
  auth.setUser({ id: 7 })
  authApi.refresh.mockReturnValueOnce(pending.promise)
  const restoring = auth.restore()
  auth.setUser({ id: 8 })
  auth.accessToken = 'new'
  pending.reject({ status: 401 })
  expect(await restoring).toBe(false)
  expect(auth.accessToken).toBe('new')
  expect(auth.user.id).toBe(8)
})
