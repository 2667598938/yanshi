// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import AdminPageHelp from '../src/components/AdminPageHelp.vue'
afterEach(() => {
  document.body.innerHTML = ''
  vi.restoreAllMocks()
})
it('names the help for the visible section, opens read-only content, and restores focus on close', async () => {
  const w = mount(AdminPageHelp, {
    attachTo: document.body,
    props: { title: '资料审核' },
    slots: { default: '<p>核对版本</p>' },
  })
  const opener = w.get('button'),
    panel = w.get('dialog'),
    closer = panel.get('button')
  panel.element.showModal = vi.fn()
  panel.element.close = vi.fn()
  expect(opener.attributes('aria-label')).toBe('资料审核帮助')
  expect(panel.attributes('aria-labelledby')).toBe(panel.get('h2').attributes('id'))
  await opener.trigger('click')
  expect(panel.element.showModal).toHaveBeenCalledOnce()
  expect(panel.text()).toContain('核对版本')
  await closer.trigger('click')
  expect(panel.element.close).toHaveBeenCalledOnce()
  await panel.trigger('close')
  expect(document.activeElement).toBe(opener.element)
  w.unmount()
})
