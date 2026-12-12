// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, activeAccountId, currentKey, db } from '../src/db'
import { useSubjectsStore } from '../src/stores/subjects'
import { useTimerStore, waitForTimerPersistence } from '../src/stores/timer'
import FocusView from '../src/views/FocusView.vue'

const localUserId = 723
let wrapper
let mountedTimer

async function mountFocusPage() {
  await activateAccount(localUserId)
  const pinia = createPinia()
  setActivePinia(pinia)
  const timer = useTimerStore(pinia)
  mountedTimer = timer
  await Promise.all([useSubjectsStore(pinia).load(), timer.load()])
  await timer.resumeOnLoad()

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/focus', component: FocusView }],
  })
  await router.push('/focus')
  wrapper = mount(FocusView, { global: { plugins: [pinia, router] } })
  return timer
}

function closeFocusPage() {
  wrapper?.unmount()
  wrapper = undefined
  // Discard the old page runtime while keeping its saved timer and account database.
  if (mountedTimer) {
    mountedTimer.current = null
    mountedTimer.rest = null
    mountedTimer.stopTicker()
    mountedTimer = undefined
  }
  db.close()
}

afterEach(async () => {
  if (activeAccountId() === localUserId) {
    closeFocusPage()
    await db.delete()
    await activateAccount(null)
  }
})

it('暂停后重载可继续原专注，保存时扣除暂停且仅写一次', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-12-06T12:00:00+08:00'))
  await activateAccount(localUserId)
  await db.subjects.put({
    id: 'math',
    name: '数学',
    color: '#6366f1',
    icon: 'book',
    archived: 0,
    order: 0,
  })
  const initialTimer = await mountFocusPage()
  await wrapper.get('.more-toggle').trigger('click')
  const stopwatch = wrapper
    .findAll('.mode-btn')
    .find((button) => button.text().includes('心流正向'))
  expect(stopwatch).toBeDefined()
  await stopwatch.trigger('click')
  await wrapper.get('#learning-content').setValue('继续推导积分题')
  const startedAt = Date.now()
  await wrapper.get('.start-btn').trigger('click')
  await vi.waitFor(() => expect(initialTimer.current).not.toBeNull())
  await vi.waitFor(() => expect(wrapper.get('.active-controls .ctl-main').text()).toBe('暂停'))
  const sessionId = initialTimer.current.id
  expect(initialTimer.current).toMatchObject({ startedAt, mode: 'stopwatch' })

  const pausedAt = startedAt + 120000
  await vi.advanceTimersByTimeAsync(pausedAt - Date.now())
  await wrapper.get('.active-controls .ctl-main').trigger('click')
  await waitForTimerPersistence()
  expect(wrapper.get('.active-controls .ctl-main').text()).toBe('继续')
  expect(wrapper.get('.clock').text()).toBe('02:00')
  expect(JSON.parse(localStorage.getItem(currentKey()))).toMatchObject({
    id: sessionId,
    paused: true,
    pausedAt,
  })
  expect(await db.sessions.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)

  closeFocusPage()
  const pauseMs = 7 * 60000
  const resumedAt = pausedAt + pauseMs
  await vi.advanceTimersByTimeAsync(resumedAt - Date.now())
  const restoredTimer = await mountFocusPage()
  expect(restoredTimer).not.toBe(initialTimer)
  expect(restoredTimer.current).toMatchObject({ id: sessionId, startedAt, paused: true, pausedAt })
  expect(wrapper.get('.active-controls .ctl-main').text()).toBe('继续')
  expect(wrapper.get('.clock').text()).toBe('02:00')
  expect(await db.sessions.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)

  await wrapper.get('.active-controls .ctl-main').trigger('click')
  await waitForTimerPersistence()
  expect(wrapper.get('.active-controls .ctl-main').text()).toBe('暂停')
  expect(restoredTimer.current).toMatchObject({
    id: sessionId,
    paused: false,
    pauseAccum: pauseMs,
    maxPauseMs: pauseMs,
  })
  const endedAt = resumedAt + 180000
  await vi.advanceTimersByTimeAsync(endedAt - Date.now())
  await wrapper.get('.active-controls .ctl-end').trigger('click')
  expect(wrapper.get('.sheet .sheet-sub').text()).toContain('5 分 0 秒')
  await wrapper.get('.sheet button.btn-tomato').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.sheet .sheet-title').text()).toBe('已记录'))
  expect(wrapper.get('.sheet .sheet-sub').text()).toContain('5 分 0 秒')

  const sessions = await db.sessions.toArray()
  expect(sessions).toHaveLength(1)
  expect(sessions[0]).toMatchObject({
    id: sessionId,
    subjectId: 'math',
    learningContent: '继续推导积分题',
    mode: 'stopwatch',
    status: 'done',
    actualSec: 300,
    startedAt,
    endedAt,
    pauseAccum: pauseMs,
    maxPauseMs: pauseMs,
  })
  const outbox = await db.outbox.toArray()
  expect(outbox).toHaveLength(1)
  expect(outbox[0]).toMatchObject({
    recordId: sessionId,
    type: 'session',
    expectedRevision: 0,
    record: { id: sessionId, actualSec: 300, pauseAccum: pauseMs },
  })
  expect(localStorage.getItem(currentKey())).toBeNull()

  closeFocusPage()
  const finalTimer = await mountFocusPage()
  expect(finalTimer.current).toBeNull()
  expect(finalTimer.effectiveSessions).toEqual(sessions)
  expect(finalTimer.totalMin).toBe(5)
  expect(await db.sessions.toArray()).toEqual(sessions)
  expect(await db.outbox.toArray()).toEqual(outbox)
})
