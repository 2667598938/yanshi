// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import Guide from '../src/components/AdminFirstGuide.vue'
it('dismisses for exactly this account and guide version; help retains the same tips', async () => {
  localStorage.clear()
  const w = mount(Guide, { attachTo: document.body, props: { accountId: 17 } })
  expect(w.findAll('section li')).toHaveLength(2)
  await w.get('section button').trigger('click')
  expect(w.find('section').exists()).toBe(false)
  expect(localStorage.getItem('yanshi:admin-guide:v1:17')).toBe('dismissed')
  expect(w.get('dialog').findAll('li')).toHaveLength(2)
  await w.setProps({ accountId: 18 })
  expect(w.find('section').exists()).toBe(true)
  await w.setProps({ accountId: 17 })
  expect(w.find('section').exists()).toBe(false)
  w.unmount()
})
