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
