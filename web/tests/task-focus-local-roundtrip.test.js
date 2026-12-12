// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { activateAccount, activeAccountId, db } from '../src/db'
import { useSubjectsStore } from '../src/stores/subjects'
import { useTasksStore } from '../src/stores/tasks'
import { useTimerStore } from '../src/stores/timer'
import FocusView from '../src/views/FocusView.vue'
import TasksView from '../src/views/TasksView.vue'

const userId = 721
const elapsedSeconds = 125
let wrapper

async function mountLearningPages() {
  const pinia = createPinia()
  setActivePinia(pinia)
  await Promise.all([
    useSubjectsStore(pinia).load(),
    useTasksStore(pinia).load(),
    useTimerStore(pinia).load(),
  ])
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/tasks', component: TasksView },
      { path: '/focus', component: FocusView },
    ],
  })
  await router.push('/tasks')
  wrapper = mount(RouterView, { global: { plugins: [pinia, router] } })
  return router
}

function taskRow(title) {
  const row = wrapper.findAll('.task-row').find((item) => item.get('.task-title').text() === title)
  expect(row).toBeDefined()
  return row
}

async function openSwitchedTaskResult(changeOriginal) {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-12-06T12:00:00+08:00'))
  await activateAccount(userId)
  const subject = await useSubjectsStore().add({
    id: 'math',
    name: '数学',
    color: '#6366f1',
    icon: 'book',
  })
  const original = await useTasksStore().add({
    title: '原任务积分题',
    subjectId: subject.id,
    acceptCriteria: '写出积分过程',
  })
  const next = await useTasksStore().add({ title: '新入口极限题', subjectId: subject.id })
  const router = await mountLearningPages()
  const timer = useTimerStore()

  await taskRow(original.title).get('button[title="为此任务专注"]').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.task-focus-result').text()).toContain(original.title))
  await wrapper.get('.start-btn').trigger('click')
  await vi.waitFor(() => expect(timer.current?.taskId).toBe(original.id))

  await router.push('/tasks')
  if (changeOriginal) await changeOriginal(original.id)
  await taskRow(next.title).get('button[title="为此任务专注"]').trigger('click')
  await vi.waitFor(() => expect(router.currentRoute.value.query.taskId).toBe(next.id))
  await vi.advanceTimersByTimeAsync(elapsedSeconds * 1000)
  await wrapper.get('.active-controls .ctl-end').trigger('click')
  await wrapper.get('.sheet button.btn-tomato').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.sheet .sheet-title').text()).toBe('已记录'))
  return { original, next, timer }
}

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  if (activeAccountId() === userId) {
    await useTimerStore().clearAll()
    await db.delete()
    await activateAccount(null)
  }
})

it('从 B 入口结束 A 的专注时，结果只允许显式完成 A，下次启动仍使用 B', async () => {
  const { original, next, timer } = await openSwitchedTaskResult()
  const saved = await db.sessions.toArray()
  expect(saved).toHaveLength(1)
  expect(saved[0]).toMatchObject({
    taskId: original.id,
    actualSec: elapsedSeconds,
    focusDay: { version: 1, zone: 'Asia/Shanghai', boundary: '00:00' },
    pauseIntervals: [],
  })
  expect(await db.tasks.get(original.id)).toEqual(original)
  expect(await db.tasks.get(next.id)).toEqual(next)

  const result = wrapper.get('.sheet .finished-task-result')
  expect(result.text()).toContain(original.title)
  expect(result.text()).toContain(original.acceptCriteria)
  await result.get('button').trigger('click')
  await vi.waitFor(() => expect(result.text()).toContain('此任务已完成'))
  expect(result.find('button').exists()).toBe(false)
  expect(await db.tasks.get(original.id)).toMatchObject({ done: 1 })
  expect(await db.tasks.get(next.id)).toEqual(next)
  expect(await db.sessions.toArray()).toEqual(saved)

  await wrapper.get('.sheet button.btn-ghost').trigger('click')
  await wrapper.get('button[aria-label="跳过复盘"]').trigger('click')
  await wrapper.get('.active-controls .ctl-end').trigger('click')
  expect(wrapper.get('.task-focus-result').text()).toContain(next.title)
  await wrapper.get('.start-btn').trigger('click')
  await vi.waitFor(() => expect(timer.current?.taskId).toBe(next.id))
})

it.each([
  ['已完成', (id) => useTasksStore().toggle(id)],
  ['已删除', (id) => useTasksStore().remove(id)],
])('原任务%s时，专注结果没有任务确认操作', async (_state, changeOriginal) => {
  const { original, next } = await openSwitchedTaskResult(changeOriginal)

  expect(wrapper.find('.sheet .finished-task-result button').exists()).toBe(false)
  expect(await db.sessions.toArray()).toMatchObject([
    { taskId: original.id, actualSec: elapsedSeconds },
  ])
  expect(await db.tasks.get(next.id)).toEqual(next)
})

it('任务发起专注只记录一次时长，显式确认后才完成原任务', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-12-06T12:00:00+08:00'))
  await activateAccount(userId)

  const subject = await useSubjectsStore().add({
    id: 'math',
    name: '数学',
    color: '#6366f1',
    icon: 'book',
  })
  const target = await useTasksStore().add({
    title: '独立订正积分题',
    subjectId: subject.id,
    acceptCriteria: '写出换元过程',
  })
  const other = await useTasksStore().add({
    title: '整理极限题',
    subjectId: subject.id,
  })
  const router = await mountLearningPages()
  const timer = useTimerStore()
  expect(wrapper.get('.rate-r > div').text()).toBe('今天 0/2 项')

  await taskRow(target.title).get('button[title="为此任务专注"]').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.task-focus-result').text()).toContain(target.title))
  expect(router.currentRoute.value).toMatchObject({
    path: '/focus',
    query: { taskId: target.id, subjectId: subject.id, content: target.title },
  })
  expect(wrapper.get('.task-focus-result').text()).toContain(target.acceptCriteria)

  const startedAt = Date.now()
  await wrapper.get('.start-btn').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.active-controls .ctl-end').text()).toBe('结束'))
  expect(timer.current).toMatchObject({ taskId: target.id, subjectId: subject.id, startedAt })
  expect(await db.sessions.count()).toBe(0)
  const endedAt = startedAt + elapsedSeconds * 1000
  await vi.advanceTimersByTimeAsync(endedAt - Date.now())
  await wrapper.get('.active-controls .ctl-end').trigger('click')
  expect(wrapper.get('.sheet .sheet-sub').text()).toContain('2 分 5 秒')
  await wrapper.get('.sheet button.btn-tomato').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.sheet .sheet-title').text()).toBe('已记录'))
  expect(wrapper.get('.sheet .sheet-sub').text()).toContain('2 分 5 秒')

  const sessions = await db.sessions.toArray()
  expect(sessions).toHaveLength(1)
  expect(sessions[0]).toMatchObject({
    taskId: target.id,
    subjectId: subject.id,
    learningContent: target.title,
    status: 'done',
    actualSec: elapsedSeconds,
    startedAt,
    endedAt,
  })
  expect(await db.tasks.get(target.id)).toEqual(target)
  expect(await db.tasks.get(other.id)).toEqual(other)
  expect(timer.taskSeconds).toEqual({ [target.id]: elapsedSeconds })

  await wrapper.get('.sheet button.btn-ghost').trigger('click')
  await wrapper.get('button[aria-label="跳过复盘"]').trigger('click')
  await wrapper.get('.active-controls .ctl-end').trigger('click')
  await router.push('/tasks')
  expect(taskRow(target.title).classes()).not.toContain('done')
  expect(taskRow(target.title).get('.task-crit').text()).toContain('已投入 2 分钟')
  expect(taskRow(other.title).get('.task-crit').text()).toContain('已投入 0 分钟')
  expect(wrapper.get('.rate-r > div').text()).toBe('今天 0/2 项')

  await taskRow(target.title).get('button[title="为此任务专注"]').trigger('click')
  await vi.waitFor(() =>
    expect(wrapper.get('.task-focus-result button').text()).toBe('已达到标准，标记任务完成'),
  )
  const confirmedAt = Date.now()
  await wrapper.get('.task-focus-result button').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.task-focus-result').text()).toContain('此任务已完成'))
  const completed = await db.tasks.get(target.id)
  expect(completed).toEqual({
    ...target,
    done: 1,
    doneAt: confirmedAt,
  })
  expect(await db.tasks.get(other.id)).toEqual(other)
  expect(await db.sessions.toArray()).toEqual(sessions)
  expect(timer.taskSeconds).toEqual({ [target.id]: elapsedSeconds })

  wrapper.unmount()
  wrapper = undefined
  db.close()
  await activateAccount(userId)
  await mountLearningPages()
  expect(taskRow(target.title).classes()).toContain('done')
  expect(taskRow(target.title).get('.task-crit').text()).toContain('累计投入 2 分钟')
  expect(taskRow(other.title).classes()).not.toContain('done')
  expect(wrapper.get('.rate-r > div').text()).toBe('今天 1/2 项')
  expect(await db.tasks.get(target.id)).toEqual(completed)
  expect(await db.tasks.get(other.id)).toEqual(other)
  expect(await db.sessions.toArray()).toEqual(sessions)
  expect(useTimerStore().effectiveSessions).toEqual(sessions)
  expect(useTimerStore().taskSeconds).toEqual({ [target.id]: elapsedSeconds })
})
