// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import RichTextEditor from '../src/shared/ui/RichTextEditor.vue'
import NoticePopup from '../src/features/notifications/components/NoticePopup.vue'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 7 } }) }))
vi.mock('../src/features/notifications/stores/liveEvents', () => ({ useLiveEventsStore: () => ({ noticesSeq: 0 }) }))
vi.mock('../src/api', () => ({
  noticeApi: { active: vi.fn().mockResolvedValue([]) },
  messageApi: { read: vi.fn() },
}))

let wrapper
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
  localStorage.clear()
})

describe('13456 富文本', () => {
  it('contenteditable 输入会同步 HTML', async () => {
    wrapper = mount(RichTextEditor, { props: { modelValue: '<p>已有内容</p>' } })
    await flushPromises()
    const body = wrapper.find('.rich-body')
    body.element.innerHTML = '<p><strong>新内容</strong></p>'
    await body.trigger('input')
    expect(wrapper.emitted('update:modelValue').at(-1)[0]).toContain('<strong>新内容</strong>')
  })

  it('公告 HTML 在弹窗中按标签渲染且不执行脚本', async () => {
    const { noticeApi } = await import('../src/api')
    noticeApi.active.mockResolvedValue([
      {
        id: 2,
        version: 1,
        title: '富文本公告',
        content: '<h2>维护</h2><p>今晚维护</p><script>window.__bad=1</script>',
        content_format: 'html',
        content_text: '维护 今晚维护',
        kind: 'maintenance',
        force: false,
        pinned: false,
        priority: 1,
        message_id: null,
      },
    ])
    wrapper = mount(NoticePopup, { attachTo: document.body })
    await flushPromises()
    expect(document.querySelector('.notice-popup-rich h2')?.textContent).toBe('维护')
    expect(window.__bad).toBeUndefined()
  })
})
