// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import ConflictDialog from '../src/components/ConflictDialog.vue'
import { syncState, resolveConflict } from '../src/sync/engine'
vi.mock('../src/sync/engine', () => ({
  syncState: { pendingConflicts: [] },
  resolveConflict: vi.fn(),
}))
it('compares the two titles before choosing, without submitting on display', async () => {
  syncState.pendingConflicts = [
    {
      id: 'local-task',
      type: 'task',
      label: '任务',
      localRecord: { title: '练习第二章' },
      serverRecord: { title: '订正第一章' },
    },
  ]
  const w = mount(ConflictDialog)
  expect(w.text()).toContain('本机：练习第二章')
  expect(w.text()).toContain('云端：订正第一章')
  expect(resolveConflict).not.toHaveBeenCalled()
  await w.get('button.local').trigger('click')
  expect(resolveConflict).toHaveBeenCalledWith('local-task', 'local')
  w.unmount()
})

it('waits for local storage and allows only a manual retry after failure', async () => {
  const { flushPromises } = await import('@vue/test-utils')
  syncState.pendingConflicts = [
    { id: 'review', type: 'mistake', label: '错题', localRecord: {}, serverRecord: {} },
  ]
  resolveConflict.mockReset()
  let rejectWrite
  resolveConflict.mockImplementationOnce(
    () =>
      new Promise((_ok, no) => {
        rejectWrite = no
      }),
  )
  const w = mount(ConflictDialog)
  await w.get('.cloud').trigger('click')
  expect(w.get('[role=status]').text()).toContain('本机')
  expect(w.get('.local').element.disabled).toBe(true)
  await w.get('.local').trigger('click')
  expect(resolveConflict).toHaveBeenCalledTimes(1)
  rejectWrite(new Error('local storage unavailable'))
  await flushPromises()
  expect(w.get('[role=alert]').text()).toContain('请重试')
  expect(w.get('.cloud').element.disabled).toBe(false)
  expect(resolveConflict).toHaveBeenCalledTimes(1)
  await w.get('.cloud').trigger('click')
  expect(resolveConflict).toHaveBeenCalledTimes(2)
  w.unmount()
})
