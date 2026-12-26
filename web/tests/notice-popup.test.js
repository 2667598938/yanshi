// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import NoticePopup from '../src/features/notifications/components/NoticePopup.vue'
import { messageApi, noticeApi } from '../src/api'

const push = vi.hoisted(() => vi.fn())
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 7 } }) }))
vi.mock('../src/features/notifications/stores/liveEvents', () => ({ useLiveEventsStore: () => ({ noticesSeq: 0 }) }))
vi.mock('../src/api', () => ({
  noticeApi: { active: vi.fn() },
  messageApi: { read: vi.fn() },
}))

const base = {
  id: 1,
  version: 1,
  title: '周三维护公告',
  content: '23:00 短时维护',
  kind: 'maintenance',
  priority: 3,
  pinned: false,
  force: false,
  message_id: 88,
  is_read: false,
  link: '/messages',
  button_label: '去查看',
}

let wrapper
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

beforeEach(() => {
  messageApi.read.mockResolvedValue({})
})

describe('公告 popup', () => {
  it('展示后“稍后再说”上报已读，并用本地版本号防重复弹', async () => {
    noticeApi.active.mockResolvedValue([base])
    wrapper = mount(NoticePopup, { attachTo: document.body })
    await flushPromises()
    expect(document.querySelector('.notice-popup h2')?.textContent).toContain('周三维护公告')
    const later = [...document.querySelectorAll('button')].find(
      (row) => row.textContent.trim() === '稍后再说',
    )
    later.click()
    await flushPromises()
    expect(messageApi.read).toHaveBeenCalledWith(88)
    expect(document.querySelector('.notice-popup')).toBeNull()
    expect(localStorage.getItem('yanshi.notice-popup.7.1.1')).toBe('1')

    wrapper.unmount()
    wrapper = mount(NoticePopup, { attachTo: document.body })
    await flushPromises()
    expect(document.querySelector('.notice-popup')).toBeNull()
  })

  it('强提醒不给关闭，只能跳详情', async () => {
    noticeApi.active.mockResolvedValue([{ ...base, force: true }])
    wrapper = mount(NoticePopup, { attachTo: document.body })
    await flushPromises()
    expect(document.querySelector('.notice-popup-close')).toBeNull()
    expect(
      [...document.querySelectorAll('button')].some((row) => row.textContent.includes('稍后')),
    ).toBe(false)
    const go = [...document.querySelectorAll('button')].find((row) =>
      row.textContent.includes('去查看'),
    )
    go.click()
    await flushPromises()
    expect(push).toHaveBeenCalledWith('/messages')
    expect(document.querySelector('.notice-popup')).toBeNull()
  })
})
