// @vitest-environment happy-dom
import { reactive } from 'vue'
import { shallowMount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach } from 'vitest'
import Support from '../src/views/SupportView.vue'
const { api, toast } = vi.hoisted(() => ({
  api: { get: vi.fn(), reply: vi.fn(), rate: vi.fn() },
  toast: vi.fn(),
}))
const route = reactive({ params: { ticketNo: 'A' } })
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../src/api', () => ({ supportApi: api }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
const row = (id, status = 'open') => ({
  ticket_no: id,
  subject: '合成工单' + id,
  status,
  messages: [],
})
const mount = () => shallowMount(Support, { global: { stubs: { RouterLink: true } } })
beforeEach(() => {
  vi.resetAllMocks()
  route.params.ticketNo = 'A'
})
it('B失败时不显示A，不允许以旧单回复或评价，重试仍读B', async () => {
  api.get
    .mockResolvedValueOnce(row('A'))
    .mockRejectedValueOnce(Error('503'))
    .mockResolvedValueOnce(row('B'))
  const w = mount()
  await flushPromises()
  route.params.ticketNo = 'B'
  await flushPromises()
  expect(w.text()).not.toContain('合成工单A')
  expect(w.find('.reply').exists()).toBe(false)
  await w.get('[role=alert] button').trigger('click')
  await flushPromises()
  expect(api.get.mock.calls.map((x) => x[0])).toEqual(['A', 'B', 'B'])
  expect(w.get('.title').text()).toBe('合成工单B')
  w.unmount()
})
it.each(['read', 'reply', 'rate'])('旧%s回执不会覆盖B或清除B的草稿', async (kind) => {
  let resolve
  const slow = () =>
    new Promise((r) => {
      resolve = r
    })
  api.get
    .mockImplementationOnce(
      kind === 'read' ? slow : async () => row('A', kind === 'rate' ? 'closed' : 'open'),
    )
    .mockResolvedValueOnce(row('B'))
  const w = mount()
  await flushPromises()
  if (kind === 'reply') {
    api.reply.mockImplementationOnce(slow)
    await w.get('.reply textarea').setValue('A补充')
    await w.get('.reply button.primary').trigger('click')
    expect(api.reply.mock.calls[0][0]).toBe('A')
  }
  if (kind === 'rate') {
    api.rate.mockImplementationOnce(slow)
    await w.get('[aria-label="3 分"]').trigger('click')
    await w.get('.rating-form .primary').trigger('click')
    expect(api.rate.mock.calls[0][0]).toBe('A')
  }
  route.params.ticketNo = 'B'
  await flushPromises()
  await w.get('.reply textarea').setValue('B未提交的内容')
  resolve(row('A'))
  await flushPromises()
  expect(w.get('.title').text()).toBe('合成工单B')
  expect(w.get('.reply textarea').element.value).toBe('B未提交的内容')
  expect(toast).not.toHaveBeenCalled()
  w.unmount()
})
