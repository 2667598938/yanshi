// 回归：时间节点删除不再卡在原生 window.confirm() 上。
// 线上实测：删除按钮点了两次，无确认框、无提示、无变化。
// 根因与自习室创建相同：remove() 先过 `if (!confirm(...)) return`。
// 修完：走应用内确认框 askConfirm；点确认才调 store.remove，点取消不调。
// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach } from 'vitest'
import TimeNodesView from '../src/features/study/pages/TimeNodesView.vue'
import { askConfirm } from '../src/shared/composables/useConfirm'

vi.mock('vue-router', () => ({ useRouter: () => ({ back: vi.fn() }) }))
const nodes = { list: [], load: vi.fn(), save: vi.fn(), remove: vi.fn() }
vi.mock('../src/features/study/stores/timeNodes', () => ({ useTimeNodesStore: () => nodes }))
vi.mock('../src/features/account/stores/profile', () => ({
  useProfileStore: () => ({ save: vi.fn() }),
}))
vi.mock('../src/features/account/stores/auth', () => ({
  useAuthStore: () => ({ user: { custom_motto: '' } }),
}))
vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm: vi.fn() }))

beforeEach(() => {
  vi.clearAllMocks()
  window.confirm = vi.fn(() => false)
  askConfirm.mockResolvedValue(true)
  nodes.list = [
    {
      id: 'node-1',
      value: {
        node_name: '测试节点',
        target_date: '2026-12-31',
        show_on_home: false,
        custom_msg: '',
      },
    },
  ]
})

it('点删除并确认后调 store.remove，且不调用 window.confirm', async () => {
  const wrapper = mount(TimeNodesView)
  await flushPromises()
  const delBtn = wrapper.findAll('button').find((b) => b.text().trim() === '删除')
  await delBtn.trigger('click')
  await flushPromises()
  expect(askConfirm).toHaveBeenCalledWith('删除这个时间节点？')
  expect(nodes.remove).toHaveBeenCalledWith('node-1')
  expect(window.confirm).not.toHaveBeenCalled()
  wrapper.unmount()
})

it('确认框点取消时不调 store.remove', async () => {
  askConfirm.mockResolvedValue(false)
  const wrapper = mount(TimeNodesView)
  await flushPromises()
  const delBtn = wrapper.findAll('button').find((b) => b.text().trim() === '删除')
  await delBtn.trigger('click')
  await flushPromises()
  expect(nodes.remove).not.toHaveBeenCalled()
  wrapper.unmount()
})

it('首页展示开关关联可见名称和说明，切换不会直接保存', async () => {
  const wrapper = mount(TimeNodesView)
  await flushPromises()
  await wrapper.get('.tn-add').trigger('click')
  const sw = wrapper.get('[role=switch]')
  expect(wrapper.get('#' + sw.attributes('aria-labelledby')).text()).toBe('在首页展示')
  expect(wrapper.get('#' + sw.attributes('aria-describedby')).text()).toContain('首页会按日期展示')
  await sw.trigger('click')
  expect(sw.attributes('aria-checked')).toBe('false')
  expect(nodes.save).not.toHaveBeenCalled()
  wrapper.unmount()
})

it('空日期将焦点送至有提示的日期框，填写时清除错误且保留名称', async () => {
  const w = mount(TimeNodesView, { attachTo: document.body })
  try {
    await w.get('.tn-add').trigger('click')
    const name = w.get('input[maxlength="80"]')
    await name.setValue('个人目标')
    const save = w.findAll('button').find((b) => b.text() === '保存节点')
    save.element.focus()
    await save.trigger('click')
    const date = w.get('input[type=date]')
    expect(document.activeElement).toBe(date.element)
    expect(date.attributes('aria-invalid')).toBe('true')
    expect(w.get('#' + date.attributes('aria-describedby')).text()).toBe('请选择有效日期')
    await date.setValue('2030-03-18')
    expect(date.attributes('aria-invalid')).toBeUndefined()
    expect(w.find('#tn-date-error').exists()).toBe(false)
    expect(name.element.value).toBe('个人目标')
    expect(nodes.save).not.toHaveBeenCalled()
  } finally {
    w.unmount()
  }
})
