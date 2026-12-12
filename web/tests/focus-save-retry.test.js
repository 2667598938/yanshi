// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { toastState } from '../src/composables/useToast'
import { activateAccount, activeAccountId, currentKey, db } from '../src/db'
import { useSubjectsStore } from '../src/stores/subjects'
import { useTimerStore } from '../src/stores/timer'
import FocusView from '../src/views/FocusView.vue'

const userId = 725
const note = '已经写完换元步骤'
const recordButton = '.sheet button.btn-tomato'
const abandonButton = '.sheet button.btn-danger'
let wrapper
let timer

async function mountFocus() {
  const pinia = createPinia()
  setActivePinia(pinia)
  timer = useTimerStore(pinia)
  await useSubjectsStore(pinia).load()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/focus', component: FocusView }],
  })
  await router.push('/focus')
  const errorHandler = vi.fn()
  wrapper = mount(FocusView, {
    global: { plugins: [pinia, router], config: { errorHandler } },
  })
  return errorHandler
}

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  if (activeAccountId() === userId) {
    await timer?.clearAll()
    timer = undefined
    await db.delete()
    await activateAccount(null)
  }
  toastState.list.splice(0)
})

it.each([
  { action: '记录并结束', button: recordButton, status: 'done', reason: 'completed' },
  { action: '放弃并保存', button: abandonButton, status: 'quit', reason: 'abandoned' },
])('$action 写入失败后可重试原专注，只提交一次', async ({ button, status, reason }) => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-12-06T12:00:00+08:00'))
  await activateAccount(userId)
  await db.subjects.put({
    id: 'math',
    name: '数学',
    color: '#6366f1',
    icon: 'book',
    order: 0,
    archived: 0,
  })
  const errorHandler = await mountFocus()
  await wrapper.get('.start-btn').trigger('click')
  await vi.waitFor(() => expect(timer.current).not.toBeNull())
  const sessionId = timer.current.id
  await vi.advanceTimersByTimeAsync(125000)
  await wrapper.get('.active-controls .ctl-end').trigger('click')
  await wrapper.get('.note-input').setValue(note)

  // Fail the outbox write after the session insert inside the real Dexie transaction.
  const fail = vi.fn(() => {
    throw new DOMException('test quota exhausted', 'QuotaExceededError')
  })
  db.outbox.hook('creating', fail)
  try {
    await wrapper.get(button).trigger('click')
    await vi.waitFor(() =>
      expect(wrapper.get('.sheet [role="alert"]').text()).toContain('本机存储空间不足'),
    )
  } finally {
    db.outbox.hook('creating').unsubscribe(fail)
  }
  expect(fail).toHaveBeenCalledTimes(1)
  expect(errorHandler).not.toHaveBeenCalled()
  expect(wrapper.get('.sheet').text()).not.toContain('已记录')
  expect(wrapper.get('.note-input').element.value).toBe(note)
  expect(wrapper.get(button).element.disabled).toBe(false)
  expect(timer.current.id).toBe(sessionId)
  expect(JSON.parse(localStorage.getItem(currentKey())).id).toBe(sessionId)
  expect(await db.sessions.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
  expect(toastState.list.some(({ msg }) => msg.includes('已记录') || msg.includes('已放弃'))).toBe(
    false,
  )

  await wrapper.get(button).trigger('click')
  expect(wrapper.get(recordButton).element.disabled).toBe(true)
  expect(wrapper.get(abandonButton).element.disabled).toBe(true)
  expect(wrapper.get('.sheet button.btn-ghost').element.disabled).toBe(true)
  await wrapper.get(button).trigger('click')
  await wrapper.get(button === recordButton ? abandonButton : recordButton).trigger('click')

  await vi.waitFor(() =>
    expect(timer.lastFinished?.session).toMatchObject({
      id: sessionId,
      status,
      end_reason: reason,
    }),
  )
  if (status === 'done') {
    await vi.waitFor(() => expect(wrapper.get('.sheet .sheet-title').text()).toBe('已记录'))
    expect(timer.lastFinished.session.note).toBe(note)
  } else {
    await vi.waitFor(() => expect(wrapper.find('.sheet:not(.review-sheet)').exists()).toBe(false))
    expect(toastState.list.some(({ msg }) => msg.includes('已放弃，保留实际专注'))).toBe(true)
  }
  expect(errorHandler).not.toHaveBeenCalled()
  expect(await db.sessions.toArray()).toEqual([timer.lastFinished.session])
  expect(await db.outbox.toArray()).toMatchObject([
    {
      type: 'session',
      recordId: sessionId,
      expectedRevision: 0,
      record: { id: sessionId, status, end_reason: reason },
    },
  ])
})
