import { expect, it, vi } from 'vitest'
import { commerceApi } from '../src/api'

vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 1 } }) }))

it('支付请求无响应会中断等待，不重新发送', async () => {
  vi.useFakeTimers()
  const fetch = vi.fn(
    (_, { signal }) =>
      new Promise((_, reject) => {
        signal.addEventListener('abort', () => reject(signal.reason))
      }),
  )
  vi.stubGlobal('fetch', fetch)
  const pending = expect(commerceApi.pay('ORIGINAL', 'wechat')).rejects.toMatchObject({
    name: 'AbortError',
  })
  await vi.advanceTimersByTimeAsync(15000)
  await pending
  expect(fetch).toHaveBeenCalledOnce()
})

it('查单只提交原订单路径，响应结束后清理计时器', async () => {
  vi.useFakeTimers()
  const fetch = vi
    .fn()
    .mockResolvedValue(new Response(JSON.stringify({ code: 0, data: { status: 'fulfilled' } })))
  vi.stubGlobal('fetch', fetch)
  await expect(commerceApi.syncPayment('ORIGINAL')).resolves.toEqual({ status: 'fulfilled' })
  expect(fetch).toHaveBeenCalledWith(
    '/api/v1/commerce/orders/ORIGINAL/sync-payment',
    expect.objectContaining({ method: 'POST', body: '{}' }),
  )
  expect(vi.getTimerCount()).toBe(0)
})
