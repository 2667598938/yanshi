// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import PersonalText from '../src/features/community/components/PersonalText.vue'
import { http } from '../src/platform/http/client'

vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn(), post: vi.fn() } }))
vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm: async () => true }))
vi.mock('../src/platform/db', () => ({
  activeAccountId: () => 302,
  localAccountScope: () => ({ isCurrent: () => true }),
}))
vi.mock('../src/features/account/stores/auth', () => ({
  useAuthStore: () => ({ user: { id: 302 } }),
}))

it('重复引文须重选，补充字符前后按码点提交，换版清除上次选择', async () => {
  const mark = { id: 'note', start: 1, end: 3, quote: '极限', note: '后者', kind: 'note' }
  const page = {
    key: 'unit',
    title: '定义',
    version: 2,
    latest: 2,
    text: '甲极限📚乙极限',
    marks: [],
  }
  const old = { ...page, version: 1, text: '📚极限', marks: [mark] }
  http.get.mockImplementation(async (url) =>
    url.endsWith('/1') ? old : url.endsWith('/2') ? page : [page],
  )
  const view = mount(PersonalText)
  const button = (name) => view.findAll('button').find((b) => b.text() === name)
  const click = async (name) => {
    await button(name).trigger('click')
    await flushPromises()
  }
  await click('我的私人文本')
  await view.get('select').setValue('unit')
  await flushPromises()
  await click('上一版')
  await click('复制到最新版')
  expect(http.post).not.toHaveBeenCalled()
  const field = view.get('[aria-label="新版原文选区"]')
  field.element.setSelectionRange(5, 7)
  await field.trigger('select')
  expect(button('复制到此选区').element.disabled).toBe(true)
  field.element.setSelectionRange(6, 8)
  await field.trigger('select')
  await click('复制到此选区')
  expect(http.post).toHaveBeenCalledWith('/v3/passages/unit/1/marks/note/copy', {
    target_version: 2,
    start: 5,
    confirmed: true,
    selection: { start: 5, end: 7, quote: '极限' },
  })
  expect(view.find('[aria-label="新版原文选区"]').exists()).toBe(false)
  view.unmount()
})
