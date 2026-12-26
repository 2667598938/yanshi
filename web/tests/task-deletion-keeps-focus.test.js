// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { getActivePinia } from 'pinia'
import TasksView from '../src/features/study/pages/TasksView.vue'
import { activateAccount, db } from '../src/platform/db'
import { useClockStore } from '../src/shared/stores/clock'
import { useTasksStore } from '../src/features/study/stores/tasks'
import { useTimerStore } from '../src/features/study/stores/timer'
import { resetSyncRuntime } from '../src/platform/sync/engine'

vi.mock('vue-router', () => ({ useRouter: () => ({ back: vi.fn(), push: vi.fn() }) }))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
// Local acceptance: keep real stores, Dexie and enqueueDelete; prevent network work.
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => ({ isLoggedIn: false }) }))

const today = '2026-12-06'
let wrapper
beforeEach(async () => {
  await activateAccount(604)
  await db.open()
  useClockStore().today = today
})
afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  resetSyncRuntime()
  useTimerStore().stopTicker()
  await db.delete()
  await activateAccount(null)
})

it.each([
  { state: '逾期待办', done: 0, dueDate: '2026-12-05' },
  { state: '已完成', done: 1, dueDate: today },
])('从任务页删除$state，仅排队任务墓碑，重开库后专注事实仍完整', async ({ done, dueDate }) => {
  const tasks = useTasksStore()
  const target = await tasks.add({ title: '删除此任务并保留专注', dueDate })
  const other = await tasks.add({ title: '保留其他任务', dueDate: today })
  // Synthetic acknowledged fixtures, not an online sync acceptance claim.
  await db.tasks.update(target.id, { _rev: 7, done, doneAt: done ? Date.now() : null })
  await db.tasks.update(other.id, { _rev: 3 })
  await db.outbox.clear()
  tasks.loaded = false
  await tasks.load()

  const endedAt = new Date('2026-12-05T12:15:00+08:00').getTime()
  await db.sessions.add({
    id: 'focus-original',
    taskId: target.id,
    subjectId: 'other',
    learningContent: '既有任务专注',
    mode: 'timer',
    status: 'done',
    plannedMin: 15,
    actualSec: 900,
    pausedMs: 0,
    startedAt: endedAt - 900000,
    endedAt,
    date: '2026-12-05',
    createdAt: endedAt,
    _rev: 4,
  })
  const originalSession = await db.sessions.get('focus-original')
  const originalOther = await db.tasks.get(other.id)
  const timer = useTimerStore()
  await timer.load()
  expect(timer.taskSeconds[target.id]).toBe(900)
  expect(await db.outbox.count()).toBe(0)

  wrapper = mount(TasksView, { global: { plugins: [getActivePinia()] } })
  const row = wrapper.findAll('.task-row').find((node) => node.text().includes(target.title))
  expect(row).toBeDefined()
  // Existing TasksView deletes immediately; there is no second confirmation dialog.
  await row.get('button.del').trigger('click')
  await vi.waitFor(() => expect(tasks.list.some((task) => task.id === target.id)).toBe(false))

  expect(wrapper.text()).not.toContain(target.title)
  expect(wrapper.text()).toContain(other.title)
  expect(await db.tasks.get(target.id)).toBeUndefined()
  expect(await db.tasks.get(other.id)).toEqual(originalOther)
  const tombstones = await db.outbox.toArray()
  expect(tombstones).toHaveLength(1)
  expect(tombstones[0]).toMatchObject({
    recordId: target.id,
    type: 'task',
    expectedRevision: 7,
    record: null,
  })
  expect(await db.sessions.count()).toBe(1)
  expect(await db.sessions.get(originalSession.id)).toEqual(originalSession)
  expect(timer.taskSeconds[target.id]).toBe(900)

  wrapper.unmount()
  wrapper = undefined
  db.close()
  await db.open()
  tasks.loaded = false
  timer.loaded = false
  await tasks.load()
  await timer.load()

  expect(tasks.list.map((task) => task.id)).toEqual([other.id])
  expect(await db.tasks.get(other.id)).toEqual(originalOther)
  expect(await db.outbox.toArray()).toEqual(tombstones)
  expect(await db.sessions.count()).toBe(1)
  expect(await db.sessions.get(originalSession.id)).toEqual(originalSession)
  expect(timer.effectiveSessions).toEqual([originalSession])
  expect(timer.taskSeconds[target.id]).toBe(900)
})
