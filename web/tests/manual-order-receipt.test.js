// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { beforeEach, expect, it, vi } from 'vitest'
import { attachmentApi, commerceApi } from '../src/api'
import Detail from '../src/views/ManualOrderDetailView.vue'

const route = reactive({ params: { orderNo: 'one' } })
const push = vi.fn()
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ push }) }))
vi.mock('../src/api', () => ({
  attachmentApi: { uploadImage: vi.fn() },
  commerceApi: {
    manualOrder: vi.fn(),
    markManualContacted: vi.fn(),
    submitManualProof: vi.fn(),
    cancelManualOrder: vi.fn(),
  },
}))
const row = (id, status) => ({
  order_no: id,
  status,
  product: { kind: 'membership', title: id },
  amount_cents: 100,
})
const deferred = () => {
  let resolve
  const promise = new Promise((r) => {
    resolve = r
  })
  return { promise, resolve }
}
const btn = (w, text) => w.findAll('button').find((b) => b.text() === text)
beforeEach(() => {
  vi.resetAllMocks()
  route.params.orderNo = 'one'
})
it.each([
  ['awaiting_review', '等待管理员确认实际收款'],
  ['confirmed', '正在等待发放权益'],
  ['fulfilled', '本单权益已发放'],
  ['refunded', '本单已记录退款'],
])('shows buyer result for %s without transfer instruction', async (state, copy) => {
  commerceApi.manualOrder.mockResolvedValue(row('one', state))
  const w = mount(Detail)
  await flushPromises()
  expect(w.text()).toContain(copy)
  expect(w.text()).not.toContain('再转账')
  await btn(w, state === 'fulfilled' ? '查看会员权益' : '联系客服').trigger('click')
  expect(push).toHaveBeenCalledWith(state === 'fulfilled' ? '/vip' : '/support')
  w.unmount()
})
it('retries GET only on the same order; wrong-id replies never render', async () => {
  commerceApi.manualOrder
    .mockRejectedValueOnce(Error('offline'))
    .mockResolvedValueOnce(row('other', 'fulfilled'))
    .mockResolvedValueOnce(row('one', 'awaiting_payment'))
  const w = mount(Detail)
  await flushPromises()
  for (let i = 0; i < 2; i++) {
    expect(w.find('[role=alert]').exists()).toBe(true)
    expect(w.find('.order-card').exists()).toBe(false)
    await btn(w, '重新读取订单').trigger('click')
    await flushPromises()
  }
  expect(commerceApi.manualOrder.mock.calls).toEqual([['one'], ['one'], ['one']])
  expect(w.text()).toContain('再转账')
  expect(commerceApi.cancelManualOrder).not.toHaveBeenCalled()
  w.unmount()
})
it('discards late previous route read', async () => {
  const pending = deferred()
  commerceApi.manualOrder
    .mockReturnValueOnce(pending.promise)
    .mockResolvedValueOnce(row('two', 'refunded'))
  const w = mount(Detail)
  route.params.orderNo = 'two'
  await flushPromises()
  pending.resolve(row('one', 'confirmed'))
  await flushPromises()
  expect(w.get('.mono').text()).toBe('two')
  expect(w.text()).toContain('已退款')
  w.unmount()
})
it('does not attach an in-flight proof upload to a different order', async () => {
  URL.createObjectURL = vi.fn(() => 'blob:synthetic')
  URL.revokeObjectURL = vi.fn()
  const upload = deferred()
  attachmentApi.uploadImage.mockReturnValue(upload.promise)
  commerceApi.manualOrder
    .mockResolvedValueOnce(row('one', 'awaiting_payment'))
    .mockResolvedValueOnce(row('two', 'confirmed'))
  const w = mount(Detail)
  await flushPromises()
  const field = w.get('input[type=file]')
  Object.defineProperty(field.element, 'files', {
    value: [new File(['x'], 'proof.png', { type: 'image/png' })],
  })
  await field.trigger('change')
  await btn(w, '提交审核').trigger('click')
  route.params.orderNo = 'two'
  await flushPromises()
  upload.resolve({ key: 'fake' })
  await flushPromises()
  expect(commerceApi.submitManualProof).not.toHaveBeenCalled()
  expect(w.get('.mono').text()).toBe('two')
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:synthetic')
  w.unmount()
})
