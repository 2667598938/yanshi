// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, vi, expect } from 'vitest'
import SupportSchedule from '../src/components/SupportSchedule.vue'
import { adminSupportApi as api } from '../src/api'
vi.mock('../src/api', () => ({
  adminSupportApi: { schedules: vi.fn(), schedule: vi.fn(), cancelSchedule: vi.fn() },
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
it('班次转 UTC，取消须二次操作', async () => {
  api.schedules.mockResolvedValue({
    alerts: true,
    auto_dispatch: true,
    items: [
      { id: 1, admin_id: 3, starts_at: '2099-01-01T04:00:00Z', ends_at: '2099-01-01T06:00:00Z' },
    ],
  })
  const w = mount(SupportSchedule, { props: { agents: [{ id: 3, nickname: '客服甲' }] } })
  w.element.open = true
  await w.trigger('toggle')
  await flushPromises()
  await w.find('select').setValue('3')
  const [a, b] = w.findAll('form input')
  await a.setValue('2099-01-01T09:00')
  await b.setValue('2099-01-01T10:00')
  await w.find('form').trigger('submit')
  await flushPromises()
  expect(api.schedule).toHaveBeenCalledWith({
    admin_id: 3,
    starts_at: new Date('2099-01-01T09:00').toISOString(),
    ends_at: new Date('2099-01-01T10:00').toISOString(),
  })
  await w.find('.shift button').trigger('click')
  expect(api.cancelSchedule).not.toHaveBeenCalled()
  await w.find('.shift button').trigger('click')
  expect(api.cancelSchedule).toHaveBeenCalledWith(1)
})
