// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, activeAccountId, db } from '../src/platform/db'
import { useClockStore } from '../src/shared/stores/clock'
import { useTasksStore } from '../src/features/study/stores/tasks'
import TasksView from '../src/features/study/pages/TasksView.vue'

const userId = 724
const firstDay = '2026-12-06'
const nextDay = '2026-12-07'
let wrapper
let clock

async function mountTaskPage() {
  await activateAccount(userId)
  const pinia = createPinia()
  setActivePinia(pinia)
  await useTasksStore(pinia).load()
  clock = useClockStore(pinia)
  // App.vue starts the same clock. Let its scheduled tick drive the view.
  clock.start()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/tasks', component: TasksView }],
  })
  await router.push('/tasks')
  wrapper = mount(TasksView, { global: { plugins: [pinia, router] } })
}

function closeTaskPage() {
  wrapper?.unmount()
  wrapper = undefined
  clock?.stop()
  clock = undefined
}

function taskRow(title) {
  const row = wrapper.findAll('.task-row').find((item) => item.get('.task-title').text() === title)
  expect(row).toBeDefined()
  return row
}

function taskSection(title) {
  const heading = taskRow(title).element.parentElement.previousElementSibling
  expect(heading?.matches('.section-title')).toBe(true)
  return heading.textContent.trim()
}

function expectCounts(total, completed, rate, actual) {
  expect(wrapper.get('.rate-r > div').text()).toBe(`今天 ${completed}/${total} 项`)
  expect(wrapper.get('.rate-num').text()).toBe(rate)
  expect(wrapper.get('.rate-l small').text()).toContain(`今天实际完成 ${actual} 项`)
  expect(
    wrapper
      .get('.ws-kpis')
      .findAll('b')
      .slice(0, 2)
      .map((item) => item.text()),
  ).toEqual([String(total), String(completed)])
}

function expectAfterMidnight() {
  expect(clock.today).toBe(nextDay)
  expect(wrapper.get('.overdue').text()).toContain('1 项已逾期')
  expect(taskSection('前一天待办')).toBe('已逾期')
  expect(taskSection('次日待办')).toBe('今天')
  expect(taskSection('未设截止日')).toBe('其他待办')
  expect(taskRow('未设截止日').get('.due').text()).toBe('未设截止日期')
  expect(taskRow('前一天已完成').classes()).toContain('done')
  expect(taskRow('补做更早的任务').classes()).toContain('done')
  expectCounts(1, 0, '0%', 0)
}

afterEach(async () => {
  closeTaskPage()
  if (activeAccountId() === userId) {
    await db.delete()
    await activateAccount(null)
  }
})

it('已打开的任务页跨午夜更新归类和统计，原任务和待发队列不变', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date(`${firstDay}T23:59:50+08:00`))
  await activateAccount(userId)
  const createdAt = Date.parse('2026-12-05T12:00:00+08:00')
  const doneAt = Date.parse(`${firstDay}T20:00:00+08:00`)
  await db.tasks.bulkAdd([
    { id: 'first-open', title: '前一天待办', dueDate: firstDay, done: 0, createdAt, _rev: 2 },
    { id: 'next-open', title: '次日待办', dueDate: nextDay, done: 0, createdAt, _rev: 1 },
    {
      id: 'first-done',
      title: '前一天已完成',
      dueDate: firstDay,
      done: 1,
      doneAt,
      createdAt,
      _rev: 3,
    },
    {
      id: 'late-done',
      title: '补做更早的任务',
      dueDate: '2026-12-05',
      done: 1,
      doneAt,
      createdAt,
      _rev: 4,
    },
  ])
  const unscheduled = await useTasksStore().add({ title: '未设截止日', dueDate: '' })
  const storedTasks = await db.tasks.orderBy('id').toArray()
  const pending = await db.outbox.toArray()
  expect(storedTasks).toHaveLength(5)
  expect(pending).toHaveLength(1)
  expect(pending[0]).toMatchObject({
    type: 'task',
    recordId: unscheduled.id,
    expectedRevision: 0,
    record: { id: unscheduled.id, dueDate: '' },
  })
  await mountTaskPage()

  expect(clock.today).toBe(firstDay)
  expect(taskSection('前一天待办')).toBe('今天')
  expect(taskSection('次日待办')).toBe('其他待办')
  expect(taskSection('未设截止日')).toBe('其他待办')
  expect(taskRow('未设截止日').get('.due').text()).toBe('未设截止日期')
  expect(wrapper.find('.overdue').exists()).toBe(false)
  expectCounts(2, 1, '50%', 2)

  await vi.advanceTimersByTimeAsync(15000)
  await nextTick()
  expectAfterMidnight()
  expect(await db.tasks.orderBy('id').toArray()).toEqual(storedTasks)
  expect(await db.outbox.toArray()).toEqual(pending)

  closeTaskPage()
  db.close()
  await mountTaskPage()
  expectAfterMidnight()
  expect(await db.tasks.orderBy('id').toArray()).toEqual(storedTasks)
  expect(await db.outbox.toArray()).toEqual(pending)
})
