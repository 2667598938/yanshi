// @vitest-environment happy-dom
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { authorizeRoute } from '../src/router/access'
import { useAuthStore } from '../src/stores/auth'
import { authApi } from '../src/api'
import { http } from '../src/api/http'
import { afterLogin, afterLogout } from '../src/sync/account'

const state = vi.hoisted(() => ({ router: null }))
vi.mock('../src/router', () => ({
  get default() {
    return state.router
  },
}))
vi.mock('../src/api', () => ({
  authApi: { refresh: vi.fn(), me: vi.fn() },
  publicApi: { config: vi.fn(async () => ({ site_name: '研时' })) },
}))
vi.mock('../src/sync/account', () => ({ afterLogin: vi.fn(), afterLogout: vi.fn() }))
vi.mock('../src/stores/timer', () => ({
  waitForTimerPersistence: vi.fn(),
  useTimerStore: () => ({ resumeOnLoad: vi.fn() }),
}))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ load: vi.fn() }) }))
vi.mock('../src/stores/subjects', () => ({ useSubjectsStore: () => ({ byId: {} }) }))
vi.mock('../src/stores/notifications', () => ({
  useNotificationsStore: () => ({ start: vi.fn(), stop: vi.fn() }),
}))
vi.mock('../src/stores/clock', () => ({ useClockStore: () => ({ start: vi.fn(), stop: vi.fn() }) }))
vi.mock('../src/composables/useGroupPresence', () => ({ useGroupPresence: vi.fn() }))
vi.mock('../src/composables/useTimerOwnership', () => ({ useTimerOwnership: vi.fn() }))
vi.mock('../src/components/DesktopNav.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/TabBar.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/SessionIssues.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/CommunityIssues.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/ToastLayer.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/ConflictDialog.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/OfflineBanner.vue', () => ({ default: { template: '<div />' } }))
beforeEach(() => {
  vi.resetAllMocks()
  document.body.innerHTML = '<div id="brand-opening"></div><div id="app">正在准备</div>'
  state.router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: { template: '<div>本人学习工作台</div>' } },
      {
        path: '/login',
        name: 'login',
        component: { template: '<div>账号登录</div>' },
        meta: { hideTabbar: true },
      },
    ],
  })
  state.router.beforeEach((to) => authorizeRoute(to, useAuthStore()))
})
afterEach(async () => {
  document.getElementById('app')?.__vue_app__?.unmount()
  document.getElementById('brand-opening')?.__vue_app__?.unmount()
  await flushPromises()
  document.body.innerHTML = ''
})
// 注意：守卫把无任何资料（无梦校/考试日期/onboarding_state）的账号视为新用户，
// 会重定向到 /onboarding；这里模拟的是回归老用户，所以 mock 用户带老用户资料。
const oldUser = (id) => ({
  id,
  role: 'member',
  target_school: 'fudan',
  exam_date: '2027-12-25',
  onboarding_state: 'done',
})

it('真实启动入口并行播放品牌层，等Cookie恢复后才进入本人首页', async () => {
  let resolve
  authApi.refresh.mockImplementation(
    () =>
      new Promise((done) => {
        resolve = done
      }),
  )
  authApi.me.mockResolvedValue(oldUser(91))
  await import('../src/main.js?startup=valid')
  await flushPromises()
  expect(document.querySelector('.brand-opening')).not.toBeNull()
  expect(state.router.currentRoute.value.matched).toHaveLength(0)
  expect(document.getElementById('app').textContent).toBe('正在准备')
  resolve({ access_token: 'test-access', user: oldUser(91) })
  await vi.waitFor(() =>
    expect(document.getElementById('app').textContent).toContain('本人学习工作台'),
  )
  expect(afterLogin).toHaveBeenCalledWith(91)
  expect(state.router.currentRoute.value.path).toBe('/')
})
it('真实启动清除已过期缓存，不曾渲染游客或旧账号首页', async () => {
  localStorage.setItem('yanshi:session', JSON.stringify({ id: 92, nickname: '过期账号' }))
  authApi.refresh.mockRejectedValueOnce({ status: 401 })
  await import('../src/main.js?startup=expired')
  await vi.waitFor(() => expect(document.getElementById('app').textContent).toContain('账号登录'))
  expect(document.getElementById('app').textContent).not.toContain('本人学习工作台')
  expect(afterLogin).not.toHaveBeenCalled()
})
it('已在首页时会话失效，立即卸载学习内容并返回登录', async () => {
  authApi.refresh.mockResolvedValueOnce({ access_token: 'test-access', user: oldUser(93) })
  authApi.me.mockResolvedValueOnce(oldUser(93))
  await import('../src/main.js?startup=cleared')
  await vi.waitFor(() =>
    expect(document.getElementById('app').textContent).toContain('本人学习工作台'),
  )
  useAuthStore().clear()
  await vi.waitFor(() => expect(state.router.currentRoute.value.path).toBe('/login'))
  expect(document.getElementById('app').textContent).not.toContain('本人学习工作台')
})

it('本人资料接口被限流时继续显示原账号的学习页', async () => {
  authApi.refresh.mockResolvedValueOnce({ access_token: 'test-access', user: oldUser(94) })
  authApi.me.mockRejectedValueOnce({ status: 429 })
  await import('../src/main.js?startup=me-throttled')
  await vi.waitFor(() =>
    expect(document.getElementById('app').textContent).toContain('本人学习工作台'),
  )
  expect(JSON.parse(localStorage.getItem('yanshi:session')).id).toBe(94)
  expect(afterLogout).not.toHaveBeenCalled()
})

it('启动续期被限流时打开原账号，不用空访问令牌查询本人资料', async () => {
  localStorage.setItem('yanshi:session', JSON.stringify(oldUser(95)))
  authApi.refresh.mockRejectedValueOnce({ status: 429 })
  await import('../src/main.js?startup=refresh-throttled')
  await vi.waitFor(() =>
    expect(document.getElementById('app').textContent).toContain('本人学习工作台'),
  )
  expect(afterLogin).toHaveBeenCalledWith(95)
  expect(authApi.me).not.toHaveBeenCalled()
  expect(afterLogout).not.toHaveBeenCalled()
})

it('本人资料被明确拒绝时清理账号并切回游客库', async () => {
  authApi.refresh.mockResolvedValueOnce({ access_token: 'test-access', user: oldUser(96) })
  authApi.me.mockRejectedValueOnce({ status: 403 })
  await import('../src/main.js?startup=me-forbidden')
  await vi.waitFor(() => expect(document.getElementById('app').textContent).toContain('账号登录'))
  expect(localStorage.getItem('yanshi:session')).toBeNull()
  expect(afterLogout).toHaveBeenCalledOnce()
})

it('访问令牌过期而续期被限流时保留会话，下一次资料请求可以成功', async () => {
  const user = oldUser(97)
  authApi.refresh
    .mockResolvedValueOnce({ access_token: 'old', user })
    .mockRejectedValueOnce({ status: 429 })
    .mockResolvedValueOnce({ access_token: 'new', user })
  authApi.me.mockImplementation(() => http.get('/auth/me'))
  const fetch = vi.fn(async (_url, { headers }) =>
    headers.Authorization === 'Bearer new'
      ? Response.json({ code: 0, data: user })
      : Response.json({ code: 40102 }, { status: 401 }),
  )
  vi.stubGlobal('fetch', fetch)
  await import('../src/main.js?startup=me-renewal-throttled')
  await vi.waitFor(() =>
    expect(document.getElementById('app').textContent).toContain('本人学习工作台'),
  )
  expect(afterLogout).not.toHaveBeenCalled()
  expect(fetch).toHaveBeenCalledTimes(1)
  expect(await useAuthStore().fetchMe()).toEqual(user)
  expect(authApi.refresh).toHaveBeenCalledTimes(3)
})

it('无缓存身份的暂时服务失败不打开游客库，手动重试明确拒绝后才进入登录', async () => {
  authApi.refresh.mockRejectedValueOnce({ status: 503 }).mockRejectedValueOnce({ status: 401 })
  await import('../src/main.js?startup=unknown-session-retry')
  await vi.waitFor(() =>
    expect(document.getElementById('app').textContent).toContain('重新确认登录状态'),
  )
  expect(afterLogin).not.toHaveBeenCalled()
  expect(afterLogout).not.toHaveBeenCalled()
  document.querySelector('#app button').click()
  await vi.waitFor(() => expect(document.getElementById('app').textContent).toContain('账号登录'))
  expect(afterLogout).toHaveBeenCalledOnce()
})

it('恢复时本机缓存暂不可写，不打开旧账号或新账号，点击重试后只载入本人', async () => {
  localStorage.setItem('yanshi:session', JSON.stringify(oldUser(98)))
  const restored = { access_token: 'test', user: oldUser(99) }
  authApi.refresh.mockResolvedValue(restored)
  authApi.me.mockResolvedValue(restored.user)
  const write = localStorage.setItem.bind(localStorage)
  const fault = vi.spyOn(localStorage, 'setItem').mockImplementation((key, value) => {
    if (key === 'yanshi:session') throw new DOMException('quota', 'QuotaExceededError')
    write(key, value)
  })
  const root = document.getElementById('app')
  try {
    await import('../src/main.js?startup=cache-retry')
    await vi.waitFor(() => expect(root.textContent).toContain('重新确认登录状态'))
    expect(afterLogin).not.toHaveBeenCalled()
    expect(afterLogout).not.toHaveBeenCalled()
    expect(authApi.me).not.toHaveBeenCalled()
    expect(state.router.currentRoute.value.matched).toHaveLength(0)
  } finally {
    fault.mockRestore()
  }
  root.querySelector('button').click()
  await vi.waitFor(() => expect(root.textContent).toContain('本人学习工作台'))
  expect(afterLogin.mock.calls).toEqual([[99]])
  expect(JSON.parse(localStorage.getItem('yanshi:session')).id).toBe(99)
})
