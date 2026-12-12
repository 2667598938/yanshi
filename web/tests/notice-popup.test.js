// @vitest-environment happy-dom
import { reactive } from 'vue'
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import NoticePopup from '../src/components/NoticePopup.vue'
import { messageApi, noticeApi } from '../src/api'

import { createMemoryHistory, createRouter } from 'vue-router'
let router, authState, eventState
function mountPopup() {
  return mount(NoticePopup, { attachTo: document.body, global: { plugins: [router] } })
}
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => authState }))
vi.mock('../src/stores/liveEvents', () => ({ useLiveEventsStore: () => eventState }))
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

beforeEach(async () => {
  authState = reactive({ isLoggedIn: true, user: { id: 7, onboarding_state: 'done' } })
  eventState = reactive({ noticesSeq: 0 })
  router = createRouter({
    history: createMemoryHistory(),
    routes: ['/', '/messages', '/other', '/onboarding'].map((path) => ({
      path,
      component: { render: () => null },
    })),
  })
  await router.push('/')

  messageApi.read.mockResolvedValue({})
})

describe('公告 popup', () => {
  it('展示后“稍后再说”上报已读，并用本地版本号防重复弹', async () => {
    noticeApi.active.mockResolvedValue([base])
    wrapper = mountPopup()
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
    wrapper = mountPopup()
    await flushPromises()
    expect(document.querySelector('.notice-popup')).toBeNull()
  })

  it('强提醒不给关闭，只能跳详情', async () => {
    noticeApi.active.mockResolvedValue([{ ...base, force: true }])
    wrapper = mountPopup()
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
    expect(router.currentRoute.value.fullPath).toBe('/messages')
    expect(document.querySelector('.notice-popup')).toBeNull()
  })
})

it.each(['deny', 'redirect', 'throw'])('详情被阻止时不标已读；可聚焦重试：%s', async (mode) => {
  const stop = router.beforeEach((to) => {
    if (mode === 'deny') return false
    if (mode === 'redirect') return to.path === '/messages' ? '/other' : true
    throw new Error('fixture')
  })
  noticeApi.active.mockResolvedValue([base])
  wrapper = mountPopup()
  await flushPromises()
  const button = document.querySelector('.notice-popup .primary')
  button.click()
  await flushPromises()
  expect(messageApi.read).not.toHaveBeenCalled()
  expect(document.querySelector('[role=alert]').textContent).toContain('未打开')
  expect(document.activeElement).toBe(button)
  expect(localStorage.getItem('yanshi.notice-popup.7.1.1')).toBeNull()
  stop()
  button.click()
  await flushPromises()
  expect(messageApi.read).toHaveBeenCalledTimes(1)
  expect(document.querySelector('.notice-popup')).toBeNull()
})
it('详情到达但已读写入失败可在同一路由重试', async () => {
  noticeApi.active.mockResolvedValue([base])
  messageApi.read.mockRejectedValueOnce(new Error('fixture offline'))
  wrapper = mountPopup()
  await flushPromises()
  const button = document.querySelector('.notice-popup .primary')
  button.click()
  await flushPromises()
  expect(router.currentRoute.value.fullPath).toBe('/messages')
  expect(document.querySelector('[role=alert]').textContent).toContain('已读状态未确认')
  expect(localStorage.getItem('yanshi.notice-popup.7.1.1')).toBeNull()
  button.click()
  await flushPromises()
  expect(messageApi.read).toHaveBeenCalledTimes(2)
  expect(document.querySelector('.notice-popup')).toBeNull()
})

it('纯文本中的标记不渲染，也不标记已读', async () => {
  noticeApi.active.mockResolvedValue([{ ...base, id: 332, content: '<b>合成文本</b>' }])
  wrapper = mountPopup()
  await flushPromises()
  const body = document.querySelector('.notice-popup-body')
  expect(body.textContent.trim()).toBe('<b>合成文本</b>')
  expect(body.querySelector('b')).toBeNull()
  expect(messageApi.read).not.toHaveBeenCalled()
})

it('当前 Markdown 公告继续支持公式，不因加载而标记已读', async () => {
  noticeApi.active.mockResolvedValue([
    { ...base, id: 333, content_format: 'markdown', content: '**公式** $x^2$' },
  ])
  wrapper = mountPopup()
  await vi.waitFor(() => expect(document.querySelector('.notice-popup-body .katex')).not.toBeNull())
  expect(document.querySelector('.notice-popup-body strong').textContent).toBe('公式')
  expect(messageApi.read).not.toHaveBeenCalled()
})

it('keeps a forced notice pending during mandatory onboarding, then offers it without a dismiss button', async () => {
  authState.user.onboarding_state = null
  await router.push('/onboarding')
  noticeApi.active.mockResolvedValue([{ ...base, force: true }])
  wrapper = mountPopup()
  await flushPromises()
  expect(document.querySelector('.notice-popup')).toBeNull()
  expect(messageApi.read).not.toHaveBeenCalled()
  authState.user.onboarding_state = 'skipped'
  await router.push('/')
  await flushPromises()
  expect(document.querySelector('.notice-popup .primary')).not.toBeNull()
  expect(document.querySelector('.notice-popup-close')).toBeNull()
  expect(messageApi.read).not.toHaveBeenCalled()
})
it('accepts the read acknowledgment for a refreshed copy of the exact same notice version and message', async () => {
  noticeApi.active.mockImplementation(async () => [{ ...base }])
  let done
  messageApi.read.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        done = resolve
      }),
  )
  wrapper = mountPopup()
  await flushPromises()
  document.querySelector('.notice-popup .primary').click()
  await flushPromises()
  eventState.noticesSeq++
  await flushPromises()
  done({})
  await flushPromises()
  expect(document.querySelector('.notice-popup')).toBeNull()
  expect(messageApi.read).toHaveBeenCalledTimes(1)
})
it.each(['version', 'message', 'notice', 'account'])(
  'does not dismiss a changed %s from an older acknowledgment',
  async (change) => {
    let next = { ...base },
      done
    noticeApi.active.mockImplementation(async () => [{ ...next }])
    messageApi.read.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          done = resolve
        }),
    )
    wrapper = mountPopup()
    await flushPromises()
    document.querySelector('.notice-popup .primary').click()
    await flushPromises()
    if (change === 'account') authState.user.id = 8
    if (change === 'version') next.version++
    if (change === 'message') next.message_id++
    if (change === 'notice') next.id++
    eventState.noticesSeq++
    await flushPromises()
    done({})
    await flushPromises()
    expect(document.querySelector('.notice-popup .primary')).not.toBeNull()
    expect(localStorage.getItem('yanshi.notice-popup.7.1.1')).toBeNull()
    expect(messageApi.read).toHaveBeenCalledTimes(1)
  },
)

it('未知公告目标不算抵达，也不离开当前页面', async () => {
  router.addRoute({
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: { render: () => null },
  })
  noticeApi.active.mockResolvedValue([{ ...base, link: '/missing-fixture' }])
  wrapper = mountPopup()
  await flushPromises()
  document.querySelector('.notice-popup .primary').click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/')
  expect(document.querySelector('[role=alert]').textContent).toContain('未打开')
  expect(messageApi.read).not.toHaveBeenCalled()
})
