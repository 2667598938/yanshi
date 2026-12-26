// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import ToastLayer from '../src/shared/ui/ToastLayer.vue'
import { toastState } from '../src/shared/composables/useToast'
import { activateAccount, db } from '../src/platform/db'
import { useClockStore } from '../src/shared/stores/clock'
import { useTasksStore } from '../src/features/study/stores/tasks'
import { resetSyncRuntime, waitForSync } from '../src/platform/sync/engine'
import TasksView from '../src/features/study/pages/TasksView.vue'

const today = '2026-12-06'
const revision = 2
let wrapper

async function openTaskPage(task) {
  await activateAccount(745)
  await db.tasks.add(task)
  const pendingId = await db.outbox.add({
    recordId: task.id,
    type: 'task',
    expectedRevision: revision,
    record: { type: 'task', id: task.id, done: task.done },
    version: 'queued-before-edit',
    createdAt: 1,
  })
  const pinia = createPinia()
  setActivePinia(pinia)
  useClockStore(pinia).today = today
  await useTasksStore(pinia).load()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/tasks', component: TasksView }],
  })
  await router.push('/tasks')
  const errorHandler = vi.fn()
  wrapper = mount(
    { render: () => [h(RouterView), h(ToastLayer)] },
    {
      global: { plugins: [pinia, router], config: { errorHandler } },
    },
  )
  return { pendingId, errorHandler }
}

afterEach(async () => {
  wrapper?.unmount()
  resetSyncRuntime()
  await waitForSync()
  toastState.list.splice(0)
  await db.delete()
  await activateAccount(null)
})

it.each([
  { action: '完成', selector: '.task-row .check', doneBefore: 0, rateAfter: '100%', doneAfter: 1 },
  {
    action: '重开',
    selector: '.task-row.done .check',
    doneBefore: 1,
    rateAfter: '0%',
    doneAfter: 0,
  },
  {
    action: '删除',
    selector: '.task-row.done .del',
    doneBefore: 1,
    rateAfter: '暂无',
    doneAfter: null,
  },
])(
  '$action写入失败时提示重试，重试后仅更新原待发记录',
  async ({ action, selector, doneBefore, rateAfter, doneAfter }) => {
    const item = {
      id: 'task-local-retry',
      title: '任务本地重试',
      dueDate: today,
      done: doneBefore,
      doneAt: doneBefore ? 1 : null,
      _rev: revision,
    }
    const { pendingId, errorHandler } = await openTaskPage(item)
    const pendingBefore = await db.outbox.toArray()
    const fail = () => {
      throw new Error('outbox update failed')
    }

    db.outbox.hook('updating', fail)
    try {
      await wrapper.get(selector).trigger('click')
      await vi.waitFor(() =>
        expect(wrapper.get('.toast-layer').text()).toContain(`任务${action}失败，请重试`),
      )
      expect(errorHandler).not.toHaveBeenCalled()
      expect(wrapper.get('.task-title').text()).toBe(item.title)
      expect(wrapper.get('.rate-num').text()).toBe(doneBefore ? '100%' : '0%')
      expect(await db.tasks.get(item.id)).toEqual(item)
      expect(await db.outbox.toArray()).toEqual(pendingBefore)
    } finally {
      db.outbox.hook('updating').unsubscribe(fail)
    }

    await wrapper.get(selector).trigger('click')
    await vi.waitFor(() => expect(wrapper.get('.rate-num').text()).toBe(rateAfter))
    const saved = await db.tasks.get(item.id)
    const changes = await db.outbox.toArray()
    expect(changes).toHaveLength(1)
    expect(changes[0]).toMatchObject({
      id: pendingId,
      recordId: item.id,
      expectedRevision: revision,
    })
    expect(changes[0].version).not.toBe(pendingBefore[0].version)
    if (doneAfter === null) {
      expect(saved).toBeUndefined()
      expect(changes[0].record).toBeNull()
      expect(wrapper.get('.toast-layer').text()).toContain('已删除任务')
    } else {
      const doneAt = doneAfter ? expect.any(Number) : null
      expect(saved).toMatchObject({ done: doneAfter, doneAt })
      expect(changes[0].record).toMatchObject({ done: doneAfter, doneAt })
    }
  },
)
