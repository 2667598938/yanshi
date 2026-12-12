// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import Dialog from '../src/components/ClearStudyRecordsDialog.vue'
let w
beforeEach(() => {
  vi.spyOn(HTMLDialogElement.prototype, 'showModal').mockImplementation(function () {
    this.open = true
  })
  vi.spyOn(HTMLDialogElement.prototype, 'close').mockImplementation(function () {
    this.open = false
  })
  w = mount(Dialog, { attachTo: document.body })
})
afterEach(() => {
  w.unmount()
  vi.restoreAllMocks()
})
it('local only: defaults off and emits the existing local action once', async () => {
  expect(w.get('input').element.checked).toBe(false)
  await w.get('.btn-danger').trigger('click')
  await w.get('.btn-danger').trigger('click')
  expect(w.emitted('confirm')).toEqual([[false]])
})
it('cloud opt-in requires a distinct review, and only the explicit terminal action emits', async () => {
  await w.get('input').setValue(true)
  await w.get('.btn-danger').trigger('click')
  expect(w.emitted('confirm')).toBeUndefined()
  expect(document.activeElement).toBe(w.get('.btn-outline').element)
  await w.get('.btn-danger').trigger('click')
  await w.get('.btn-danger').trigger('click')
  expect(w.emitted('confirm')).toEqual([[true]])
})
it('canceling cloud review emits no deletion', async () => {
  await w.get('input').setValue(true)
  await w.get('.btn-danger').trigger('click')
  await w.get('dialog').trigger('cancel')
  expect(w.emitted('confirm')).toBeUndefined()
  expect(w.emitted('cancel')).toHaveLength(1)
})
