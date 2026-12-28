// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { activateAccount, db } from '../src/platform/db'
import { useClockStore } from '../src/shared/stores/clock'
import { useTasksStore } from '../src/features/study/stores/tasks'
import TasksView from '../src/features/study/pages/TasksView.vue'

vi.mock('vue-router', () => ({ useRouter: () => ({}) }))

const today = '2026-10-26'
const yesterday = '2026-10-25'
const tomorrow = '2026-10-27'
let pinia
let tasks
let wrapper

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  useClockStore().today = today
  tasks = useTasksStore()
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

function mountView() {
  wrapper = mount(TasksView, { global: { plugins: [pinia] } })
}

function expectTodayCounts(total, completed, rate) {
  expect(wrapper.get('.rate-r > div').text()).toBe(`今天 ${completed}/${total} 项`)
  expect(wrapper.get('.rate-num').text()).toBe(rate)
  const kpis = wrapper.get('.ws-kpis').findAll('b')
  expect(kpis[0].text()).toBe(String(total))
  expect(kpis[1].text()).toBe(String(completed))
}

it('顶部和右栏按到期日统计今日任务，补做旧任务只计入实际完成量', async () => {
  tasks.list = [
    {
      id: 'planned-done',
      title: '今日计划已完成',
      dueDate: today,
      done: 1,
      doneAt: new Date(`${yesterday}T12:00:00+08:00`).getTime(),
    },
    { id: 'planned-open', title: '今日计划待办', dueDate: today, done: 0 },
    {
      id: 'late-done',
      title: '补做旧任务',
      dueDate: yesterday,
      done: 1,
      doneAt: new Date(`${today}T12:00:00+08:00`).getTime(),
    },
    { id: 'late-open', title: '逾期任务', dueDate: yesterday, done: 0 },
    { id: 'future', title: '未来任务', dueDate: tomorrow, done: 0 },
    { id: 'unscheduled', title: '未排期任务', dueDate: '', done: 0 },
  ]

  mountView()

  expectTodayCounts(2, 1, '50%')
  expect(wrapper.get('.rate-l small').text()).toContain('今天实际完成 1 项')

  useClockStore().today = tomorrow
  await nextTick()

  expectTodayCounts(1, 0, '0%')
})

it('没有今日任务时顶部和右栏都显示零，完成率显示暂无', () => {
  mountView()

  expectTodayCounts(0, 0, '暂无')
})

it('本地完成和重开任务后，两个区域随已保存状态更新', async () => {
  await activateAccount(759)
  try {
    const task = await tasks.add({ title: '今天复习', dueDate: today })
    mountView()
    expectTodayCounts(1, 0, '0%')

    await tasks.toggle(task.id)
    expect(await db.tasks.get(task.id)).toMatchObject({ done: 1, doneAt: expect.any(Number) })
    expect(await db.outbox.where('recordId').equals(task.id).first()).toMatchObject({
      record: { done: 1 },
    })
    expectTodayCounts(1, 1, '100%')

    await tasks.toggle(task.id)
    expect(await db.tasks.get(task.id)).toMatchObject({ done: 0, doneAt: null })
    expect(await db.outbox.where('recordId').equals(task.id).first()).toMatchObject({
      record: { done: 0 },
    })
    expectTodayCounts(1, 0, '0%')
  } finally {
    await db.delete()
    await activateAccount(null)
  }
})

it('游客新建真实任务，刷新恢复和完成后只留在本机，不加入同步队列', async () => {
  await activateAccount(null)
  try {
    const task = await tasks.add({ title: '游客本机练习', dueDate: today })
    expect(await db.tasks.get(task.id)).toMatchObject({ title: task.title, source: 'guest_local' })
    expect(await db.outbox.count()).toBe(0)
    tasks.$reset()
    await tasks.load()
    await tasks.toggle(task.id)
    expect(await db.tasks.get(task.id)).toMatchObject({ done: 1, source: 'guest_local' })
    expect(await db.outbox.count()).toBe(0)
    await tasks.remove(task.id)
    expect(await db.tasks.get(task.id)).toBeUndefined()
    expect(await db.outbox.count()).toBe(0)
  } finally {
    await db.delete()
  }
})
