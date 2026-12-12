import { it, expect, vi } from 'vitest'
import { useAuthStore } from '../src/stores/auth'
import { authApi } from '../src/api'
vi.mock('../src/api', () => ({ authApi: { refresh: vi.fn() } }))
it.each([401, 403])('恢复会话被明确拒绝（%i）时清除缓存身份', async (status) => {
  const auth = useAuthStore()
  auth.user = { id: 7, nickname: '缓存账号' }
  auth.persist()
  authApi.refresh.mockRejectedValueOnce({ status })
  expect(await auth.restore()).toBe(false)
  expect(auth.isLoggedIn).toBe(false)
  expect(localStorage.getItem('yanshi:session')).toBeNull()
})
it('启动续期被限流时保留本人缓存，稍后可用同一账号恢复', async () => {
  const auth = useAuthStore()
  const user = { id: 7, nickname: '缓存账号' }
  auth.setUser(user)
  authApi.refresh.mockRejectedValueOnce({ status: 429 })
  expect(await auth.restore()).toBe(false)
  expect(auth.accessToken).toBe('')
  expect(JSON.parse(localStorage.getItem('yanshi:session'))).toEqual(user)
  authApi.refresh.mockResolvedValueOnce({ access_token: 'fresh', user })
  expect(await auth.tryRefresh()).toBe(true)
  expect(auth.accessToken).toBe('fresh')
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
