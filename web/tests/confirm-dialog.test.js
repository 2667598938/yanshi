// 复现：线上自习室创建 / 凭码加入 / 时间节点删除三处失败的共同根因——
// 它们都卡在原生 window.confirm() 上，且 confirm 返回 false 时静默 return，
// 没有任何提示。在原生弹窗被抑制的环境（云端浏览器 / WebView）里 confirm
// 不出现、直接返回 false，于是操作“点了没反应”。
// 期望：改用应用内确认框（useConfirm），不再调用 window.confirm；
// 用户点“确认”后操作继续执行，点“取消”则不执行且不报错。
// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import ConfirmDialog from '../src/components/ConfirmDialog.vue'
import { askConfirm, askInput, confirmState } from '../src/composables/useConfirm'

it('askConfirm：点确认返回 true，点取消返回 false，且不调用 window.confirm', async () => {
  // happy-dom 本来就没有 window.confirm；先装一个桩，断言它全程没被调用。
  window.confirm = vi.fn(() => false)
  const spy = vi.spyOn(window, 'confirm')
  const pending = askConfirm('删除这个时间节点？')
  await flushPromises()
  expect(confirmState.visible).toBe(true)
  expect(confirmState.message).toBe('删除这个时间节点？')
  const wrapper = mount(ConfirmDialog)
  expect(wrapper.text()).toContain('删除这个时间节点？')
  await wrapper.find('[data-testid="confirm-ok"]').trigger('click')
  await expect(pending).resolves.toBe(true)
  expect(confirmState.visible).toBe(false)
  expect(spy).not.toHaveBeenCalled()
  wrapper.unmount()

  const pending2 = askConfirm('退出这个自习室？')
  await flushPromises()
  const wrapper2 = mount(ConfirmDialog)
  await wrapper2.find('[data-testid="confirm-cancel"]').trigger('click')
  await expect(pending2).resolves.toBe(false)
  wrapper2.unmount()
  spy.mockRestore()
})

it('askInput：点确认返回输入内容，点取消返回 null，且不调用 window.prompt', async () => {
  window.prompt = vi.fn(() => null)
  const spy = vi.spyOn(window, 'prompt')
  const pending = askInput('删除原因（必填，会通知作者）', { minLength: 5 })
  await flushPromises()
  const wrapper = mount(ConfirmDialog)
  const input = wrapper.find('[data-testid="confirm-input"]')
  await input.setValue('内容违规删除')
  await wrapper.find('[data-testid="confirm-ok"]').trigger('click')
  await expect(pending).resolves.toBe('内容违规删除')
  expect(spy).not.toHaveBeenCalled()
  wrapper.unmount()

  const pending2 = askInput('删除原因（必填，会通知作者）', { minLength: 5 })
  await flushPromises()
  const wrapper2 = mount(ConfirmDialog)
  await wrapper2.find('[data-testid="confirm-cancel"]').trigger('click')
  await expect(pending2).resolves.toBeNull()
  wrapper2.unmount()
  spy.mockRestore()
})

it('askInput：输入不足 minLength 时不关闭、不返回', async () => {
  const pending = askInput('删除原因（必填，会通知作者）', { minLength: 5 })
  await flushPromises()
  const wrapper = mount(ConfirmDialog)
  await wrapper.find('[data-testid="confirm-input"]').setValue('短')
  await wrapper.find('[data-testid="confirm-ok"]').trigger('click')
  await flushPromises()
  expect(confirmState.visible).toBe(true)
  expect(wrapper.text()).toContain('至少5字')
  await wrapper.find('[data-testid="confirm-cancel"]').trigger('click')
  await expect(pending).resolves.toBeNull()
  wrapper.unmount()
})

it('队列确认：取消为初始焦点，同一按钮的重复点击不得确认下一项', async () => {
  const opener = document.createElement('button')
  document.body.append(opener)
  opener.focus()
  const wrapper = mount(ConfirmDialog, { attachTo: document.body })
  try {
    const first = askConfirm('第一项')
    const second = askConfirm('第二项')
    await flushPromises()
    expect(document.activeElement).toBe(wrapper.get('[data-testid="confirm-cancel"]').element)
    const ok = wrapper.get('[data-testid="confirm-ok"]').element
    ok.click()
    ok.click()
    await expect(first).resolves.toBe(true)
    await flushPromises()
    expect(confirmState.message).toBe('第二项')
    expect(confirmState.visible).toBe(true)
    expect(document.activeElement).toBe(wrapper.get('[data-testid="confirm-cancel"]').element)
    await wrapper.get('dialog').trigger('cancel')
    await expect(second).resolves.toBe(false)
    await flushPromises()
    expect(document.activeElement).toBe(opener)
  } finally {
    wrapper.unmount()
    opener.remove()
  }
})
