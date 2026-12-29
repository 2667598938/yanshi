// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { useRoomReads } from '../src/composables/useRoomReads'
import { roomApi } from '../src/api'

vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 2 } }) }))

it('挂起的房间读取在 15 秒后中止，期间多个轮询合并为一次新读取', async () => {
  vi.useFakeTimers()
  const received = []
  const fetch = vi
    .fn()
    .mockImplementationOnce(
      (url, { signal }) =>
        new Promise((resolve, reject) => {
          signal.addEventListener('abort', () => reject(signal.reason))
        }),
    )
    .mockResolvedValueOnce(new Response(JSON.stringify({ code: 0, data: { revision: 'new' } })))
  vi.stubGlobal('fetch', fetch)
  const wrapper = mount({
    setup() {
      useRoomReads({
        isCurrent: () => true,
        onVisibility: vi.fn(),
        async read(current) {
          const data = await roomApi.get(7).catch(() => null)
          if (current() && data) received.push(data.revision)
        },
      })
      return () => null
    },
  })
  try {
    await vi.advanceTimersByTimeAsync(14999)
    expect(fetch).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    await flushPromises()
    expect(fetch.mock.calls[0][1].signal.aborted).toBe(true)
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(received).toEqual(['new'])
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
    vi.useRealTimers()
  }
})

it.each([
  ['预览', () => roomApi.preview(7)],
  ['共享保存', () => roomApi.updateSharing(7, { revision: 'current', fields: [], days: 1 })],
])('%s 的网络请求挂起时到时中止，不自动重发', async (_, request) => {
  vi.useFakeTimers()
  const fetch = vi.fn(
    (url, { signal }) =>
      new Promise((resolve, reject) => {
        signal?.addEventListener('abort', () => reject(signal.reason))
      }),
  )
  vi.stubGlobal('fetch', fetch)
  const result = request().catch((error) => error)
  await vi.advanceTimersByTimeAsync(15000)
  expect(fetch).toHaveBeenCalledTimes(1)
  expect(fetch.mock.calls[0][1].signal?.aborted).toBe(true)
  expect((await result).name).toBe('AbortError')
})
