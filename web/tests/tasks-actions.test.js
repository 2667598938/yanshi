// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { getActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { useTasksStore } from '../src/stores/tasks'
import { useClockStore } from '../src/stores/clock'
import TasksView from '../src/views/TasksView.vue'

const mocks = vi.hoisted(() => ({ toast: vi.fn() }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn(), back: vi.fn() }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))

let wrapper
afterEach(() => wrapper?.unmount())
function render() {
  const tasks = useTasksStore()
  tasks.list = [{ id: 'pending', title: '复习极限', subjectId: 'other', dueDate: '2026-01-01', done: 0 }]
  useClockStore().today = '2026-01-02'
  wrapper = mount(TasksView, { global: { plugins: [getActivePinia()], stubs: { SubjectIcon: true } } })
  return tasks
}

it('任务更新期间锁住同一任务的完成和删除入口，失败后保留任务并允许重试', async () => {
  const tasks = render()
  let reject
  const toggle = vi.spyOn(tasks, 'toggle').mockImplementationOnce(() => new Promise((_, fail) => { reject = fail }))
    .mockResolvedValueOnce()
  await wrapper.get('.task-row .check').trigger('click')
  expect(wrapper.get('.task-row .check').element.disabled).toBe(true)
  expect(wrapper.get('.task-row .del').element.disabled).toBe(true)
  await wrapper.get('.task-row .check').trigger('click')
  expect(toggle).toHaveBeenCalledTimes(1)
  reject(new Error('本机存储空间不足'))
  await flushPromises()
  expect(mocks.toast).toHaveBeenCalledWith('本机存储空间不足')
  expect(tasks.list[0].done).toBe(0)
  expect(wrapper.get('.task-row .check').element.disabled).toBe(false)
  await wrapper.get('.task-row .check').trigger('click')
  expect(toggle).toHaveBeenCalledTimes(2)
})

it('删除失败明确提示且不报成功，原任务保留可再操作', async () => {
  const tasks = render()
  vi.spyOn(tasks, 'remove').mockRejectedValueOnce(new Error('删除写入失败'))
  await wrapper.get('.task-row .del').trigger('click')
  await flushPromises()
  expect(mocks.toast).toHaveBeenCalledWith('删除写入失败')
  expect(mocks.toast).not.toHaveBeenCalledWith('已删除任务')
  expect(tasks.list).toHaveLength(1)
  expect(wrapper.get('.task-row .del').element.disabled).toBe(false)
})
