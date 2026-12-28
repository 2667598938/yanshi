// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { h, nextTick } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { http } from '../src/platform/http/client'
import OfflineBanner from '../src/platform/sync/components/OfflineBanner.vue'
import { activateAccount, db } from '../src/platform/db'
import { useAuthStore } from '../src/features/account/stores/auth'
import { useTasksStore } from '../src/features/study/stores/tasks'
import { resetSyncRuntime, syncNow, waitForSync } from '../src/platform/sync/engine'
import TasksView from '../src/features/study/pages/TasksView.vue'

const userId = 703
const title = '离线保存的高数任务'
let wrapper

async function mountTaskPage() {
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore(pinia).user = { id: userId }
  await useTasksStore(pinia).load()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/tasks', component: TasksView }],
  })
  await router.push('/tasks')
  wrapper = mount(
    { render: () => [h(OfflineBanner), h(RouterView)] },
    {
      global: { plugins: [pinia, router] },
    },
  )
}

function expectOneOpenTask() {
  expect(wrapper.findAll('.task-title').map((row) => row.text())).toEqual([title])
  expect(wrapper.get('.rate-r > div').text()).toBe('今天 0/1 项')
  expect(wrapper.get('.rate-num').text()).toBe('0%')
  expect(
    wrapper
      .get('.ws-kpis')
      .findAll('b')
      .slice(0, 2)
      .map((kpi) => kpi.text()),
  ).toEqual(['1', '0'])
}

afterEach(async () => {
  wrapper?.unmount()
  resetSyncRuntime()
  await waitForSync()
  await db.delete()
  await activateAccount(null)
})

it('任务页断网保存后可重载，恢复连接后重放旧同步命令并保留一条任务', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+08:00'))
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  let online = true
  let cloudTask
  vi.spyOn(navigator, 'onLine', 'get').mockImplementation(() => online)
  const get = vi.spyOn(http, 'get').mockImplementation(async (path) => {
    if (!online) throw new TypeError('offline')
    if (path === '/time-nodes') return []
    expect(path).toBe('/sync/records')
    return { records: cloudTask ? [cloudTask] : [], cursor: cloudTask ? 1 : 0 }
  })
  const post = vi.spyOn(http, 'post').mockImplementation(async (_path, { changes }) => {
    if (!online) throw new TypeError('offline')
    const [{ id, record }] = changes
    cloudTask = { id, revision: 1, record }
    return { changed: [cloudTask] }
  })

  await activateAccount(userId)
  await mountTaskPage()
  expect(await syncNow()).toBe(true)

  online = false
  window.dispatchEvent(new Event('offline'))
  await wrapper.get('.page > button').trigger('click')
  const sheet = wrapper.get('.sheet')
  await sheet.get('input[maxlength="200"]').setValue(title)
  await sheet.get('button.btn-primary').trigger('click')
  await vi.waitFor(() => expect(wrapper.find('.sheet').exists()).toBe(false))

  const savedRows = await db.tasks.toArray()
  expect(savedRows).toHaveLength(1)
  const [saved] = savedRows
  expect(saved).toMatchObject({ title, dueDate: '2026-10-26', done: 0 })
  const pendingRows = await db.outbox.toArray()
  expect(pendingRows).toHaveLength(1)
  const [outboxItem] = pendingRows
  expect(outboxItem).toMatchObject({
    recordId: saved.id,
    type: 'task',
    expectedRevision: 0,
    record: { id: saved.id, title },
  })
  expectOneOpenTask()

  await vi.advanceTimersByTimeAsync(1500)
  await waitForSync()
  const pending = await db.syncMeta.get('pendingLearningCommand')
  const command = {
    operationId: pending?.value.operationId,
    changes: [{ id: saved.id, expectedRevision: 0, record: outboxItem.record }],
  }
  expect(command.operationId).toEqual(expect.any(String))
  expect(post.mock.calls).toEqual([['/sync/commands', command]])
  expect(await db.outbox.count()).toBe(1)

  wrapper.unmount()
  wrapper = undefined
  resetSyncRuntime()
  db.close()
  await activateAccount(userId)
  await mountTaskPage()
  expectOneOpenTask()
  expect(wrapper.find('.offline-bar').exists()).toBe(true)

  online = true
  window.dispatchEvent(new Event('online'))
  await waitForSync()
  await nextTick()

  expect(post.mock.calls).toEqual([
    ['/sync/commands', command],
    ['/sync/commands', command],
  ])
  expect(get.mock.calls.filter(([path]) => path === '/sync/records').at(-1)).toEqual([
    '/sync/records',
    { query: { since: 0 } },
  ])
  expect(await db.tasks.toArray()).toEqual([{ ...saved, _rev: 1 }])
  expect(useTasksStore().list).toEqual([{ ...saved, _rev: 1 }])
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  expect(wrapper.find('.offline-bar').exists()).toBe(false)
  expectOneOpenTask()
})
