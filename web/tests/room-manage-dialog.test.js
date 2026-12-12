// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import RoomManageDialog from '../src/components/RoomManageDialog.vue'
let wrapper, opener
afterEach(() => {
  wrapper?.unmount()
  opener?.remove()
})
it('opens with safe focus, Esc requests dismissal unless saving; unmount restores trigger and scroll', async () => {
  opener = document.createElement('button')
  document.body.append(opener)
  opener.focus()
  const before = document.documentElement.style.overflow
  wrapper = mount(RoomManageDialog, {
    attachTo: document.body,
    props: { label: '房间管理' },
    slots: { default: '<button>解散自习室</button>' },
  })
  expect(wrapper.get('dialog').element.open).toBe(true)
  expect(document.activeElement.getAttribute('aria-label')).toBe('关闭房间设置')
  await wrapper.get('dialog').trigger('cancel')
  expect(wrapper.emitted('dismiss')).toHaveLength(1)
  await wrapper.setProps({ busy: true })
  await wrapper.get('dialog').trigger('cancel')
  expect(wrapper.emitted('dismiss')).toHaveLength(1)
  wrapper.unmount()
  wrapper = null
  expect(document.activeElement).toBe(opener)
  expect(document.documentElement.style.overflow).toBe(before)
})
