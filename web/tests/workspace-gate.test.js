// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import WorkspaceGate from '../src/admin/components/WorkspaceGate.vue'
import { http } from '../src/platform/http/client'

vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn(), post: vi.fn() } }))
vi.mock('../src/features/account/stores/auth', () => ({
  useAuthStore: () => ({ logout: vi.fn() }),
}))

it('会话检查完成前不接收后台凭据，提交失败后清空敏感输入', async () => {
  let reject
  http.get.mockReturnValueOnce(
    new Promise((_, fail) => {
      reject = fail
    }),
  )
  const view = mount(WorkspaceGate)
  try {
    const fields = view.findAll('input')
    expect(fields).toHaveLength(3)
    expect(fields.every((field) => field.element.disabled)).toBe(true)
    reject({ status: 403 })
    await flushPromises()
    expect(fields.every((field) => !field.element.disabled)).toBe(true)
    await fields[0].setValue('operator')
    await fields[1].setValue('synthetic')
    await fields[2].setValue('000000')
    http.post.mockRejectedValueOnce({ status: 403, message: '验证失败' })
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(http.post).toHaveBeenCalledTimes(1)
    expect(view.get('[role="alert"]').text()).toBe('验证失败')
    expect(fields.map((field) => field.element.value)).toEqual(['operator', '', ''])
  } finally {
    view.unmount()
  }
})
