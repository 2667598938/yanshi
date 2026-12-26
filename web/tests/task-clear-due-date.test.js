// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, db } from '../src/platform/db'
import { useAuthStore } from '../src/features/account/stores/auth'
import { useClockStore } from '../src/shared/stores/clock'
import { useTasksStore } from '../src/features/study/stores/tasks'
import { resetSyncRuntime } from '../src/platform/sync/engine'
import TasksView from '../src/features/study/pages/TasksView.vue'

const userId = 705
const today = '2026-10-26'
let wrapper

async function mountTasks() {
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore(pinia).user = { id: userId }
  useClockStore(pinia).today = today
  const tasks = useTasksStore(pinia)
  await tasks.load()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/tasks', component: TasksView }],
  })
  await router.push('/tasks')
  wrapper = mount(TasksView, { global: { plugins: [pinia, router] } })
  return tasks
}

function taskBody(title) {
  const row = wrapper.findAll('.task-body').find((body) => body.get('.task-title').text() === title)
  expect(row).toBeDefined()
  return row
}

function expectToday(total) {
  expect(wrapper.get('.rate-r > div').text()).toBe(`今天 1/${total} 项`)
  expect(
    wrapper
      .get('.ws-kpis')
      .findAll('b')
      .slice(0, 2)
      .map((kpi) => kpi.text()),
  ).toEqual([String(total), '1'])
}

afterEach(async () => {
  wrapper?.unmount()
  resetSyncRuntime()
  await db.delete()
  await activateAccount(null)
})

it('清空既有任务的截止日期后保留原任务，其他待办和今日统计在重载后保持正确', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  await activateAccount(userId)
  const task = {
    id: 'reschedule-me',
    title: '重读高数笔记',
    dueDate: today,
    done: 0,
    doneAt: null,
    createdAt: 1,
    subjectId: 'math',
    phase: 'custom',
    acceptCriteria: '整理要点',
    estimatedMin: 20,
    _rev: 7,
  }
  const other = {
    ...task,
    id: 'keep-completed',
    title: '已完成的英语复习',
    done: 1,
    doneAt: 2,
    _rev: 3,
  }
  await db.tasks.bulkAdd([task, other])
  await mountTasks()
  expectToday(2)

  await taskBody(task.title).trigger('click')
  const sheet = wrapper.get('.sheet')
  const date = sheet.get('input[type="date"]')
  expect(date.element.value).toBe(today)
  await date.setValue('')
  await sheet.get('button.btn-primary').trigger('click')
  await vi.waitFor(() => expect(wrapper.find('.sheet').exists()).toBe(false))

  const updated = { ...task, dueDate: '' }
  expect(await db.tasks.get(task.id)).toEqual(updated)
  expect(await db.tasks.get(other.id)).toEqual(other)
  expect(await db.outbox.toArray()).toMatchObject([
    {
      recordId: task.id,
      type: 'task',
      expectedRevision: task._rev,
      record: { id: task.id, dueDate: '' },
    },
  ])
  expectToday(1)

  wrapper.unmount()
  wrapper = undefined
  resetSyncRuntime()
  db.close()
  await activateAccount(userId)
  const reloaded = await mountTasks()

  expect(reloaded.list).toEqual(expect.arrayContaining([updated, other]))
  expect(reloaded.list).toHaveLength(2)
  const undated = taskBody(task.title)
  expect(undated.get('.due').text()).toBe('未设截止日期')
  expect(undated.element.closest('.card').previousElementSibling.textContent.trim()).toBe(
    '其他待办',
  )
  expectToday(1)

  await undated.trigger('click')
  expect(wrapper.get('.sheet input[type="date"]').element.value).toBe('')
})
