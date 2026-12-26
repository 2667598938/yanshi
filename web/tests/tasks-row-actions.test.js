// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useClockStore } from '../src/shared/stores/clock'
import { useTasksStore } from '../src/features/study/stores/tasks'
import TasksView from '../src/features/study/pages/TasksView.vue'

let wrapper

async function openTasks() {
  const pinia = createPinia()
  useClockStore(pinia).today = '2026-12-07'
  useTasksStore(pinia).list = [
    { id: 'late', title: '逾期任务', dueDate: '2026-12-06', done: 0, subjectId: 'math' },
    { id: 'today', title: '今日任务', dueDate: '2026-12-07', done: 0 },
    { id: 'future', title: '未来任务', dueDate: '2026-12-08', done: 0 },
    { id: 'done', title: '已完成任务', dueDate: '2026-12-07', done: 1, doneAt: 1 },
  ]
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/tasks', component: TasksView },
      { path: '/focus', component: { template: '<div />' } },
    ],
  })
  await router.push('/tasks')
  wrapper = mount(TasksView, { attachTo: document.body, global: { plugins: [pinia, router] } })
  return router
}

function rowWithTitle(title) {
  return wrapper.findAll('.task-row').find((row) => row.get('.task-title').text() === title)
}

afterEach(() => {
  wrapper?.unmount()
})

it('逾期、今日、未来和已完成行的现有操作按任务标题区分', async () => {
  await openTasks()
  const expected = [
    ['逾期任务', ['完成任务', '删除任务', '为此任务专注', '编辑任务']],
    ['今日任务', ['完成任务', '为此任务专注', '编辑任务']],
    ['未来任务', ['完成任务', '为此任务专注', '编辑任务']],
    ['已完成任务', ['重开任务', '删除任务']],
  ]
  for (const [title, actions] of expected) {
    expect(
      rowWithTitle(title)
        .findAll('button')
        .map((button) => button.attributes('aria-label')),
    ).toEqual(actions.map((action) => `${action}：${title}`))
  }
})

it('逾期编辑按钮可聚焦并打开原任务表单，专注保留任务上下文', async () => {
  const router = await openTasks()
  const overdue = rowWithTitle('逾期任务')
  const edit = overdue.get('button[aria-label="编辑任务：逾期任务"]')
  expect(edit.element.tabIndex).toBe(0)
  edit.element.focus()
  expect(document.activeElement).toBe(edit.element)
  await edit.trigger('click')
  expect(wrapper.get('.sheet-title').text()).toBe('编辑任务')
  expect(wrapper.get('.sheet input[maxlength="200"]').element.value).toBe('逾期任务')
  await wrapper.get('.sheet button.btn-ghost').trigger('click')

  await overdue.get('button[aria-label="为此任务专注：逾期任务"]').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/focus')
  expect(router.currentRoute.value.query).toEqual({
    taskId: 'late',
    subjectId: 'math',
    content: '逾期任务',
  })
})
