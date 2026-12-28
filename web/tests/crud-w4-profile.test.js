// @vitest-environment happy-dom
// W4 编辑资料核对：/me/account → SettingsCategoryView 的 profile 弹层。
// 结论：无需改动——昵称/签名是文本输入（任务明确定不用动），
// 虚拟形象 8 选已是胶囊形态，保存/取消按钮已有保存中禁用态。
// 本文件把这份核对钉成测试，防止以后有人把裸控件塞回来。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const authState = vi.hoisted(() => ({
  user: { id: 1, nickname: '研友', target_school: '', exam_date: '', onboarding_state: '' },
  isVip: false,
  isAdmin: false,
  fetchMe: vi.fn(),
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
  useRoute: () => ({ params: { category: 'account' }, query: {} }),
}))
vi.mock('../src/api', () => ({
  schoolApi: { list: vi.fn().mockResolvedValue([]) },
  timerApi: {},
  authApi: { me: vi.fn() },
  publicApi: { config: vi.fn().mockResolvedValue({ enabled_auth_channels: [] }) },
  attachmentApi: {},
  messageApi: { unread: vi.fn().mockResolvedValue({ count: 0 }) },
}))
vi.mock('../src/platform/db', () => {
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
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/features/notifications/composables/useNotificationPreference', () => ({
  useNotificationPreference: () => ({ toggle: vi.fn(), busy: false }),
}))
vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm: vi.fn(), askInput: vi.fn() }))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => authState }))

import { publicApi } from '../src/api'
import { db } from '../src/platform/db'
import SettingsCategoryView from '../src/features/account/pages/SettingsCategoryView.vue'

let wrapper
let pinia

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

it('编辑资料弹层：昵称/签名是文本输入，虚拟形象 8 选胶囊，无裸下拉/数字/checkbox', async () => {
  wrapper = mount(SettingsCategoryView, {
    global: {
      plugins: [pinia],
      stubs: { ProfileCard: { template: '<div />' }, BlobImage: { template: '<img />' } },
    },
  })
  await flushPromises()
  await flushPromises()
  const editRow = wrapper.findAll('button').find((b) => b.text().includes('编辑个人资料'))
  await editRow.trigger('click')
  await flushPromises()
  const sheet = wrapper.get('.sheet')
  expect(sheet.findAll('.figure-cell')).toHaveLength(8)
  expect(sheet.find('input[maxlength="40"]').exists()).toBe(true)
  expect(sheet.find('input[maxlength="80"]').exists()).toBe(true)
  expect(sheet.find('select').exists()).toBe(false)
  expect(sheet.find('input[type="number"]').exists()).toBe(false)
  expect(sheet.find('input[type="checkbox"]').exists()).toBe(false)
  const saveBtn = sheet.findAll('button').find((b) => b.text().includes('保存'))
  expect(saveBtn.exists()).toBe(true)
  expect(saveBtn.element.disabled).toBe(false)
  expect(
    sheet
      .findAll('button')
      .find((b) => b.text().trim() === '取消')
      .exists(),
  ).toBe(true)
})
