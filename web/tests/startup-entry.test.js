// @vitest-environment happy-dom
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { authorizeRoute } from '../src/app/router/access'
import { useAuthStore } from '../src/features/account/stores/auth'
import { authApi } from '../src/api'
import { afterLogin } from '../src/platform/sync/account'

const state = vi.hoisted(() => ({ router: null }))
vi.mock('../src/app/router', () => ({
  get default() {
    return state.router
  },
}))
vi.mock('../src/api', () => ({
  authApi: { refresh: vi.fn(), me: vi.fn() },
  publicApi: { config: vi.fn(async () => ({ site_name: '研时' })) },
}))
vi.mock('../src/platform/sync/account', () => ({ afterLogin: vi.fn(), afterLogout: vi.fn() }))
vi.mock('../src/features/study/stores/timer', () => ({ useTimerStore: () => ({ resumeOnLoad: vi.fn() }) }))
vi.mock('../src/features/account/stores/profile', () => ({ useProfileStore: () => ({ load: vi.fn() }) }))
vi.mock('../src/features/study/stores/subjects', () => ({ useSubjectsStore: () => ({ byId: {} }) }))
vi.mock('../src/features/notifications/stores/notifications', () => ({
  useNotificationsStore: () => ({ start: vi.fn(), stop: vi.fn() }),
}))
vi.mock('../src/shared/stores/clock', () => ({ useClockStore: () => ({ start: vi.fn(), stop: vi.fn() }) }))
vi.mock('../src/features/rooms/composables/useGroupPresence', () => ({ useGroupPresence: vi.fn() }))
vi.mock('../src/features/study/composables/useTimerOwnership', () => ({ useTimerOwnership: vi.fn() }))
vi.mock('../src/app/components/DesktopNav.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/app/components/TabBar.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/features/account/components/SessionIssues.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/features/community/components/CommunityIssues.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/shared/ui/ToastLayer.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/platform/sync/components/ConflictDialog.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/platform/sync/components/OfflineBanner.vue', () => ({ default: { template: '<div />' } }))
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

it('启动时本人资料请求被限流，仍可进入原账号首页', async () => {
  authApi.refresh.mockResolvedValueOnce({ access_token: 'test-access', user: oldUser(94) })
  authApi.me.mockRejectedValueOnce({ status: 429 })
  await import('../src/main.js?startup=limited')
  await vi.waitFor(() =>
    expect(document.getElementById('app').textContent).toContain('本人学习工作台'),
  )
  expect(useAuthStore().user.id).toBe(94)
  expect(useAuthStore().accessToken).toBe('test-access')
})
