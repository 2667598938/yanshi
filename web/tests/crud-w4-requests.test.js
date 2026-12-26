// @vitest-environment happy-dom
// W4 功能申请核对：功能胶囊、字符计数、提交中禁用态、空态都已在，
// 本批只补一处——理由不足 5 字时提交按钮禁用，不再靠点后 toast 拦截。
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'
import RequestsView from '../src/features/account/pages/RequestsView.vue'
import { requestApi } from '../src/api'

const toast = vi.hoisted(() => vi.fn())
vi.mock('vue-router', () => ({
  useRouter: () => ({ back: vi.fn(), push: vi.fn() }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => ({ isVip: false }) }))
vi.mock('../src/api', () => ({ requestApi: { mine: vi.fn(), create: vi.fn(), withdraw: vi.fn() } }))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast }) }))

let wrapper
beforeEach(() => {
  vi.clearAllMocks()
})
afterEach(() => {
  wrapper?.unmount()
})

async function render(rows = []) {
  requestApi.mine.mockResolvedValue(rows)
  wrapper = mount(RequestsView)
  await flushPromises()
  await flushPromises()
}

function submitBtn() {
  return wrapper
    .findAll('button')
    .find((b) => b.text().includes('提交申请') || b.text().includes('提交中'))
}

it('功能胶囊、字符计数、空态都在', async () => {
  await render([])
  const pills = wrapper.findAll('.feature-pill')
  expect(pills.map((p) => p.text())).toEqual(['AI 问答权限', '资料区完整链接', '其他功能'])
  expect(wrapper.get('.count').text()).toBe('0/500')
  expect(wrapper.text()).toContain('还没有申请记录')
})

it('理由不足 5 字时提交按钮禁用，写够后才可点', async () => {
  await render([])
  expect(submitBtn().element.disabled).toBe(true)
  await wrapper.get('textarea').setValue('abcd')
  expect(submitBtn().element.disabled).toBe(true)
  expect(wrapper.get('.count').text()).toBe('4/500')
  await wrapper.get('textarea').setValue('需要下载数学讲义')
  expect(submitBtn().element.disabled).toBe(false)
})

it('提交中按钮禁用并显示提交中，成功后理由清空、新记录进列表', async () => {
  await render([])
  const created = {
    id: 7,
    feature_label: 'AI 问答权限',
    status: 'pending',
    reason: '需要下载数学讲义',
    created_at: '2026-12-01T00:00:00Z',
  }
  let finish
  requestApi.create.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve
    }),
  )
  await wrapper.get('textarea').setValue('需要下载数学讲义')
  await submitBtn().trigger('click')
  await flushPromises()
  expect(submitBtn().text()).toContain('提交中')
  expect(submitBtn().element.disabled).toBe(true)
  finish(created)
  await flushPromises()
  expect(requestApi.create).toHaveBeenCalledWith({ feature: 'ai', reason: '需要下载数学讲义' })
  expect(wrapper.get('textarea').element.value).toBe('')
  expect(wrapper.get('.count').text()).toBe('0/500')
  expect(wrapper.text()).toContain('需要下载数学讲义')
  expect(wrapper.text()).not.toContain('还没有申请记录')
})
