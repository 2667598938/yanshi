// @vitest-environment happy-dom
// W4 时间节点：日期加 mdWeekLabel 中文提示，首页展示 checkbox 改开关，
// 节点寄语/长寄语加 500 字计数，保存加防重复提交。
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'
import TimeNodesView from '../src/features/study/pages/TimeNodesView.vue'
import { askConfirm } from '../src/shared/composables/useConfirm'

vi.mock('vue-router', () => ({ useRouter: () => ({ back: vi.fn() }) }))
const nodes = { list: [], load: vi.fn(), save: vi.fn(), remove: vi.fn() }
vi.mock('../src/features/study/stores/timeNodes', () => ({ useTimeNodesStore: () => nodes }))
vi.mock('../src/features/account/stores/profile', () => ({ useProfileStore: () => ({ save: vi.fn() }) }))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => ({ user: { custom_motto: '' } }) }))
vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm: vi.fn() }))
vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn().mockResolvedValue([]), post: vi.fn() } }))

let wrapper
beforeEach(() => {
  vi.clearAllMocks()
  askConfirm.mockResolvedValue(true)
  nodes.list = [
    {
      id: 'node-1',
      value: {
        node_name: '考研初试',
        target_date: '2026-12-31',
        show_on_home: false,
        custom_msg: '',
      },
    },
  ]
})
afterEach(() => {
  wrapper?.unmount()
})

async function openEdit() {
  wrapper = mount(TimeNodesView)
  await flushPromises()
  const editBtn = wrapper.findAll('button').find((b) => b.text().includes('编辑'))
  await editBtn.trigger('click')
  await flushPromises()
  return wrapper.get('.tn-sheet')
}

it('日期下方显示中文提示，首页展示是开关不是 checkbox', async () => {
  const sheet = await openEdit()
  expect(sheet.find('.date-hint').text()).toBe('12月31日 周四')
  expect(sheet.find('input[type="checkbox"]').exists()).toBe(false)
  const sw = sheet.find('button[role="switch"]')
  expect(sw.exists()).toBe(true)
  expect(sw.attributes('aria-checked')).toBe('false')
  await sw.trigger('click')
  expect(sw.attributes('aria-checked')).toBe('true')
  await sw.trigger('click')
  expect(sw.attributes('aria-checked')).toBe('false')
})

it('节点寄语与长寄语都有 500 字计数', async () => {
  const sheet = await openEdit()
  await sheet.find('textarea').setValue('这一程，走到这里就好。')
  expect(sheet.text()).toContain('11/500')
  await wrapper.find('.tn-motto-input').setValue('abc')
  expect(wrapper.find('.tn-motto').text()).toContain('3/500')
})

it('保存中按钮禁用并显示保存中，重复点击只调一次保存', async () => {
  const sheet = await openEdit()
  let finish
  nodes.save.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve
    }),
  )
  const saveBtn = sheet.findAll('button').find((b) => b.text().includes('保存节点'))
  await saveBtn.trigger('click')
  await saveBtn.trigger('click')
  await flushPromises()
  expect(saveBtn.text()).toContain('保存中')
  expect(saveBtn.element.disabled).toBe(true)
  expect(nodes.save).toHaveBeenCalledTimes(1)
  finish()
  await flushPromises()
})
