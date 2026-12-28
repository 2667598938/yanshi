// @vitest-environment happy-dom
// W4 院校管理：排序裸 number 输入改步进器（±1，clamp 1–99）；
// 删除二次确认沿用 c0f6c19 的 danger 口径（confirmLabel '删除'）。
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'
import SchoolAdminView from '../src/features/schools/pages/SchoolAdminView.vue'
import { db } from '../src/platform/db'
import { attachmentApi, schoolApi } from '../src/api'
import { askConfirm } from '../src/shared/composables/useConfirm'

const toast = vi.hoisted(() => vi.fn())
const route = vi.hoisted(() => ({ query: {} }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ back: vi.fn(), push: vi.fn() }),
  useRoute: () => route,
}))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/features/account/stores/profile', () => ({ useProfileStore: () => ({ save: vi.fn() }) }))
vi.mock('../src/api', () => ({
  schoolApi: { list: vi.fn(), update: vi.fn(), create: vi.fn(), remove: vi.fn() },
  attachmentApi: { uploadImage: vi.fn() },
  aiApi: {},
}))
vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm: vi.fn() }))

let wrapper
beforeEach(() => {
  route.query = {}
  vi.clearAllMocks()
  askConfirm.mockResolvedValue(true)
})
afterEach(async () => {
  wrapper?.unmount()
  await db.delete()
})

async function render(rows) {
  await db.open()
  schoolApi.list.mockResolvedValue(rows)
  wrapper = mount(SchoolAdminView, { global: { stubs: { BlobImage: true } } })
  await vi.waitFor(() =>
    expect(wrapper.get('input[maxlength="80"]').element.value).toBe(rows[0]?.name || ''),
  )
  await wrapper.get('.advanced-toggle').trigger('click')
  await flushPromises()
}

const row = (over = {}) => ({
  key: 'fudan',
  name: '复旦大学',
  short: '复旦',
  info: {},
  album_keys: [],
  sort_order: 5,
  ...over,
})

it('排序是步进器不是裸 number 输入：±1 步进', async () => {
  await render([row()])
  expect(wrapper.find('input[type="number"]').exists()).toBe(false)
  const stepper = wrapper.get('.stepper')
  expect(stepper.find('.tnum').text()).toBe('5')
  await stepper.find('button[aria-label="排序加 1"]').trigger('click')
  expect(stepper.find('.tnum').text()).toBe('6')
  await stepper.find('button[aria-label="排序减 1"]').trigger('click')
  expect(stepper.find('.tnum').text()).toBe('5')
})

it('排序步进器 clamp 到 1–99', async () => {
  await render([row({ sort_order: 1 })])
  const stepper = wrapper.get('.stepper')
  await stepper.find('button[aria-label="排序减 1"]').trigger('click')
  expect(stepper.find('.tnum').text()).toBe('1')
  wrapper.unmount()
  await db.delete()
  await render([row({ sort_order: 99 })])
  const stepper2 = wrapper.get('.stepper')
  await stepper2.find('button[aria-label="排序加 1"]').trigger('click')
  expect(stepper2.find('.tnum').text()).toBe('99')
})

it('删除院校走 danger 口径二次确认，确认后才调接口', async () => {
  await render([row()])
  schoolApi.remove.mockResolvedValue(undefined)
  const delBtn = wrapper.findAll('button').find((b) => b.text().trim() === '删除')
  await delBtn.trigger('click')
  await flushPromises()
  expect(askConfirm).toHaveBeenCalledWith('删除这所院校？删除后，首页与梦校墙将不再展示它。', {
    danger: true,
    confirmLabel: '删除',
  })
  expect(schoolApi.remove).toHaveBeenCalledWith('fudan')
})
