// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import PageSearch from '../src/components/PageSearch.vue'

vi.mock('vue-router', () => ({ useRouter: () => ({}), useRoute: () => ({ fullPath: '/admin' }) }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ isLoggedIn: true }) }))
vi.mock('../src/router/pageSearch', () => ({
  searchablePages: () => [{ path: '/admin', title: '后台' }],
  pageMatches: (pages) => pages,
}))

let wrapper
afterEach(() => {
  wrapper?.unmount()
  document.body.replaceChildren()
})

it.each(['input', 'textarea', 'select', '[role=textbox]'])(
  '编辑 %s 时页面搜索不接管快捷键',
  (tag) => {
    wrapper = mount(PageSearch, { attachTo: document.body })
    const field = document.createElement(tag.startsWith('[') ? 'div' : tag)
    if (tag.startsWith('[')) field.setAttribute('role', 'textbox')
    document.body.append(field)
    const key = new KeyboardEvent('keydown', {
      key: 'k',
      metaKey: true,
      bubbles: true,
      cancelable: true,
    })
    field.dispatchEvent(key)
    expect(key.defaultPrevented).toBe(false)
    expect(document.querySelector('dialog').open).toBe(false)
  },
)
