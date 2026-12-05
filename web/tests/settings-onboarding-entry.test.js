// @vitest-environment happy-dom
vi.mock('../src/components/EmailVerification.vue', () => ({ default: { template: '<div />' } }))
// P1 新手引导入口：没学完保留在“我的/设置 → 账号与会员”里，学完后彻底消失。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { reactive } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const authState = vi.hoisted(() => ({
  user: { id: 1, nickname: '研友', target_school: '', exam_date: '', onboarding_state: '' },
  isVip: false, isAdmin: false, fetchMe: vi.fn(),
}))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }), useRoute: () => ({ params: { category: 'account' }, query: {} }) }))
vi.mock('../src/api', () => ({
  schoolApi: { list: vi.fn().mockResolvedValue([]) },
  timerApi: {},
  authApi: { me: vi.fn() },
  publicApi: { config: vi.fn().mockResolvedValue({ enabled_auth_channels: [] }) },
  attachmentApi: {},
  messageApi: { unread: vi.fn().mockResolvedValue({ count: 0 }) },
}))
vi.mock('../src/db', () => {
  const db = { kv: { get: vi.fn(), put: vi.fn() }, syncMeta: { get: vi.fn().mockResolvedValue(undefined) } }
  return { db, activeAccountId: () => null, localAccountScope: () => ({ db, isCurrent: () => true, assertCurrent() {} }), currentKey: () => 'test' }
})
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/composables/useNotificationPreference', () => ({ useNotificationPreference: () => ({ toggle: vi.fn(), busy: false }) }))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: vi.fn(), askInput: vi.fn() }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => authState }))

import { publicApi } from '../src/api'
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
  authState.user = reactive({ id: 1, nickname: '研友', target_school: '', exam_date: '', onboarding_state: '' })
  await render()
  expect(wrapper.get('.onboarding-entry').text()).toContain('新手引导')
  expect(wrapper.get('.onboarding-entry').text()).toContain('第一次')

  authState.user.onboarding_state = 'skipped'
  await flushPromises()
  expect(wrapper.get('.onboarding-entry').text()).toContain('继续')
})

it('学完后设置里的新手引导入口彻底消失', async () => {
  authState.user = reactive({ id: 1, nickname: '研友', target_school: 'fudan', exam_date: '2027-12-25', onboarding_state: 'done' })
  await render()
  expect(wrapper.find('.onboarding-entry').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('新手引导')
})
