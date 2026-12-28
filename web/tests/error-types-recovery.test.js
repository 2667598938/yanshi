// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import { activateAccount, db } from '../src/platform/db'
import { errorTypeApi } from '../src/api'
import ErrorTypesView from '../src/features/study/pages/ErrorTypesView.vue'

vi.mock('vue-router', () => ({ useRouter: () => ({ back: vi.fn() }) }))
vi.mock('../src/api', () => ({ errorTypeApi: { list: vi.fn(), create: vi.fn() } }))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))

it('T17 首次列表未到与重复回车时不提交残缺快照，保留旧选项及新增选项', async () => {
  await activateAccount(901)
  let listReady, saved
  errorTypeApi.list.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        listReady = resolve
      }),
  )
  errorTypeApi.create.mockImplementation(
    () =>
      new Promise((resolve) => {
        saved = resolve
      }),
  )
  const view = mount(ErrorTypesView)
  try {
    const field = view.get('.add-row input')
    const button = view.get('.add-row button')
    await field.setValue('新选项')
    await field.trigger('keyup.enter')
    expect(errorTypeApi.create).not.toHaveBeenCalled()
    expect(button.element.disabled).toBe(true)
    listReady({ presets: [], custom: [{ id: 1, name: '已有选项' }] })
    await vi.waitFor(() => expect(view.text()).toContain('已有选项'))
    await field.trigger('keyup.enter')
    await field.trigger('keyup.enter')
    expect(errorTypeApi.create).toHaveBeenCalledTimes(1)
    saved({ id: 2, name: '新选项' })
    await vi.waitFor(async () => {
      const cached = await db.kv.get('confirmed-error-types-v1')
      expect(cached.custom.map((x) => x.name)).toEqual(['已有选项', '新选项'])
    })
  } finally {
    view.unmount()
    await activateAccount(null)
  }
})

it('未获取初始清单时保留输入和重试入口，恢复后允许提交', async () => {
  await activateAccount(902)
  errorTypeApi.list
    .mockRejectedValueOnce({ status: 503, message: '稍后重试' })
    .mockResolvedValueOnce({ presets: [], custom: [] })
  const view = mount(ErrorTypesView)
  try {
    await view.get('.add-row input').setValue('重试前输入')
    await vi.waitFor(() => expect(view.get('[role=alert]').text()).toContain('未能读取'))
    expect(view.get('.add-row button').element.disabled).toBe(true)
    await view
      .findAll('button')
      .find((b) => b.text() === '重新读取类型')
      .trigger('click')
    await vi.waitFor(() => expect(view.get('.add-row button').element.disabled).toBe(false))
    expect(view.get('.add-row input').element.value).toBe('重试前输入')
  } finally {
    view.unmount()
    await activateAccount(null)
  }
})
