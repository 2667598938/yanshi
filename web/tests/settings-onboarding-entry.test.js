// @vitest-environment happy-dom
// 账号设置保留引导与使用指引入口。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { reactive } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const ui = vi.hoisted(() => ({ category: 'account', replace: vi.fn() }))
const authState = vi.hoisted(() => ({
  user: { id: 1, nickname: '研友', target_school: '', exam_date: '', onboarding_state: '' },
  isVip: false,
  isAdmin: false,
  fetchMe: vi.fn(),
  logout: vi.fn(),
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: ui.replace }),
  useRoute: () => ({ params: { category: ui.category }, query: {} }),
}))
vi.mock('../src/api', () => ({
  schoolApi: { list: vi.fn().mockResolvedValue([]) },
  timerApi: {},
  authApi: { me: vi.fn() },
  publicApi: { config: vi.fn().mockResolvedValue({ enabled_auth_channels: [] }) },
  attachmentApi: {},
  messageApi: { unread: vi.fn().mockResolvedValue({ count: 0 }) },
}))
vi.mock('../src/db', () => {
  const db = {
    kv: { get: vi.fn(), put: vi.fn() },
    syncMeta: { get: vi.fn().mockResolvedValue(undefined) },
  }
  return {
    db,
    activeAccountId: () => null,
    localAccountScope: () => ({ db, isCurrent: () => true, assertCurrent() {} }),
    currentKey: () => 'test',
  }
})
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/composables/useNotificationPreference', () => ({
  useNotificationPreference: () => ({ toggle: vi.fn(), busy: false }),
}))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: vi.fn(), askInput: vi.fn() }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => authState }))

import { askConfirm } from '../src/composables/useConfirm'
import { publicApi, authApi } from '../src/api'
import { db } from '../src/db'
import SettingsCategoryView from '../src/views/SettingsCategoryView.vue'

let wrapper
let pinia

async function render() {
  wrapper = mount(SettingsCategoryView, {
    global: {
      plugins: [pinia],
      stubs: { ProfileCard: { template: '<div />' }, BlobImage: { template: '<img />' } },
    },
  })
  await flushPromises()
  await flushPromises()
}

beforeEach(() => {
  ui.category = 'account'
  authState.logout.mockClear()
  pinia = createPinia()
  setActivePinia(pinia)
  authState.fetchMe.mockResolvedValue(undefined)
  publicApi.config.mockResolvedValue({ enabled_auth_channels: [] })
  db.kv.get.mockResolvedValue(undefined)
  db.kv.put.mockResolvedValue(undefined)
})

afterEach(() => {
  wrapper?.unmount()
})

it('没学完时设置里有新手引导入口，文案区分第一次与继续', async () => {
  authState.user = reactive({
    id: 1,
    nickname: '研友',
    target_school: '',
    exam_date: '',
    onboarding_state: '',
  })
  await render()
  expect(wrapper.get('.onboarding-entry').text()).toContain('新手引导')
  expect(wrapper.get('.onboarding-entry').text()).toContain('第一次')

  authState.user.onboarding_state = 'skipped'
  await flushPromises()
  expect(wrapper.get('.onboarding-entry').text()).toContain('继续')
})

it('学完后依然可以从账号设置找到使用指引', async () => {
  authState.user = reactive({
    id: 1,
    nickname: '研友',
    target_school: 'fudan',
    exam_date: '2027-12-25',
    onboarding_state: 'done',
  })
  await render()
  expect(wrapper.get('.onboarding-entry').text()).toContain('查看使用指引')
})

it.each([
  [{ id: 1, password_email_policy_blocked: true }, true],
  [{ id: 1, password_email_policy_blocked: false }, false],
  [{ id: 1 }, false],
  [undefined, false],
  [{ id: 2, password_email_policy_blocked: true }, false],
])(
  'uses only the current self decision for the switch-account confirmation',
  async (policy, blocked) => {
    authState.user = { id: 1 }
    await render()
    authApi.me.mockResolvedValueOnce(policy)
    askConfirm.mockClear().mockResolvedValueOnce(false)
    await wrapper
      .findAll('button')
      .find((x) => x.text().includes('切换账号'))
      .trigger('click')
    await flushPromises()
    expect(askConfirm).toHaveBeenCalledTimes(1)
    expect(askConfirm.mock.calls[0][0].includes('不能用这个邮箱')).toBe(blocked)
  },
)

it.each(['network', 'timeout', 'changed-account', 'mismatch'])(
  'ordinary exit remains available without acting on stale policy: %s',
  async (mode) => {
    ui.category = 'data'
    authState.user = { id: 1 }
    await render()
    askConfirm.mockClear()
    let settle
    if (mode === 'network') authApi.me.mockRejectedValueOnce(new Error('offline'))
    else if (mode === 'mismatch')
      authApi.me.mockResolvedValueOnce({ id: 9, password_email_policy_blocked: true })
    else
      authApi.me.mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            settle = resolve
          }),
      )
    await wrapper
      .findAll('button')
      .find((x) => x.text().includes('退出登录'))
      .trigger('click')
    if (mode === 'changed-account') {
      authState.user = { id: 2 }
      settle({ id: 1, password_email_policy_blocked: true })
    }
    if (mode === 'timeout') await new Promise((resolve) => setTimeout(resolve, 1550))
    await flushPromises()
    expect(authState.logout).toHaveBeenCalledTimes(mode === 'changed-account' ? 0 : 1)
    expect(askConfirm).not.toHaveBeenCalled()
    if (mode === 'timeout') {
      settle({ id: 1, password_email_policy_blocked: true })
      await flushPromises()
      expect(askConfirm).not.toHaveBeenCalled()
      expect(authState.logout).toHaveBeenCalledTimes(1)
    }
  },
)
