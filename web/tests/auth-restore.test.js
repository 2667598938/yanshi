import { it, expect, vi } from 'vitest'
import { useAuthStore } from '../src/stores/auth'
import { authApi } from '../src/api'
vi.mock('../src/api', () => ({ authApi: { refresh: vi.fn(), me: vi.fn() } }))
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

it.each([429, 503])('无缓存身份时暂时不能确认登录态 %i，不自动进入游客空间', async (status) => {
  const auth = useAuthStore()
  authApi.refresh.mockRejectedValueOnce({ status })
  await expect(auth.restore({ reportUnavailable: true })).rejects.toMatchObject({ status })
  expect(auth.user).toBeNull()
})

it.each([401, 403, 429])('本人资料被拒绝或限流 %i，区分会话失效', async (status) => {
  const auth = useAuthStore()
  auth.setUser({ id: 7 })
  auth.accessToken = 'test'
  authApi.me.mockRejectedValueOnce({ status })
  await expect(auth.fetchMe()).rejects.toMatchObject({ status })
  expect(auth.user?.id).toBe(status === 429 ? 7 : undefined)
  expect(JSON.parse(localStorage.getItem('yanshi:session'))?.id).toBe(
    status === 429 ? 7 : undefined,
  )
})

it.each(['me', 'refresh'])('A→B→A 后原会话的迟到拒绝不能清掉新会话：%s', async (method) => {
  const auth = useAuthStore()
  auth.setUser({ id: 7 })
  let reject
  authApi[method].mockImplementationOnce(
    () =>
      new Promise((_, fail) => {
        reject = fail
      }),
  )
  const pending = method === 'me' ? auth.fetchMe().catch((error) => error) : auth.tryRefresh()
  auth.setUser({ id: 8 })
  auth.setUser({ id: 7 })
  auth.accessToken = 'new-access'
  reject({ status: 403 })
  await pending
  expect(auth.user.id).toBe(7)
  expect(auth.accessToken).toBe('new-access')
})
