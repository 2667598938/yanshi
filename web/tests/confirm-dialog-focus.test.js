// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it } from 'vitest'
import ConfirmDialog from '../src/shared/ui/ConfirmDialog.vue'
import { askConfirm } from '../src/shared/composables/useConfirm'
it('危险操作默认聚焦取消，键盘焦点留在弹窗中，取消后回到原按钮',async()=>{
  const button = document.createElement('button')
  document.body.append(button)
  button.focus()
  const wrapper = mount(ConfirmDialog,{attachTo:document.body})
  try {
    const result = askConfirm('删除成绩？',{danger:true})
    await flushPromises()
    const cancel = wrapper.get('.cancel')
    expect(document.activeElement).toBe(cancel.element)
    await cancel.trigger('keydown',{key:'Tab',shiftKey:true})
    expect(document.activeElement).toBe(wrapper.get('.ok').element)
    await wrapper.get('.ok').trigger('keydown',{key:'Escape'})
    expect(await result).toBe(false)
    await flushPromises()
    expect(document.activeElement).toBe(button)
  } finally {
    wrapper.unmount()
    button.remove()
  }
})
