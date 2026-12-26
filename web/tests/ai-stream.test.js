import { afterEach, expect, it, vi } from 'vitest'

vi.mock('../src/features/account/stores/auth', () => ({
  useAuthStore: () => ({ user: { id: 1 }, accessToken: 'session' }),
}))

import { streamPost } from '../src/platform/http/client'

const encoder = new TextEncoder()
function serve(...pieces) {
  const body = new ReadableStream({
    start(controller) {
      for (const piece of pieces) {
        controller.enqueue(typeof piece === 'string' ? encoder.encode(piece) : piece)
      }
      controller.close()
    },
  })
  vi.stubGlobal(
    'fetch',
    vi.fn(
      async () =>
        new Response(body, {
          headers: { 'Content-Type': 'text/event-stream; charset=utf-8' },
        }),
    ),
  )
}

const event = (sequence, type, extra = {}) =>
  'data: ' +
  JSON.stringify({
    run_id: 'run',
    sequence,
    type,
    ...(type === 'delta' ? { text: '片段' } : {}),
    ...extra,
  }) +
  '\r\n\r\n'

afterEach(() => vi.unstubAllGlobals())

it('decodes byte-by-byte UTF-8, split CRLF, multiple data lines, and the final frame', async () => {
  const start = event(1, 'status', { state: 'waiting_first_token' })
  const delta = 'data: {"run_id":"run","sequence":2,\r\ndata: "type":"delta","text":"你好"}\r\n\r\n'
  const done = event(3, 'done', { state: 'succeeded' }).trimEnd()
  const bytes = encoder.encode(': heartbeat\r\n\r\n' + start + delta + delta + done)
  serve(...[...bytes].map((byte) => Uint8Array.of(byte)))
  const received = []
  await streamPost('/ai/chat/stream', {}, (frame) => received.push(frame))
  expect(received.map((frame) => frame.type)).toEqual(['status', 'delta', 'done'])
  expect(received[1].text).toBe('你好')
})

it.each([
  ['missing terminal', event(1, 'delta')],
  ['invalid event before done', 'data: {"type":\n\n' + event(1, 'done')],
  ['invalid final event after done', event(1, 'done') + 'data: {"type":'],
  ['sequence gap', event(2, 'delta') + event(3, 'done')],
  ['event after done', event(1, 'done') + event(2, 'delta')],
  ['incomplete UTF-8', Uint8Array.of(0xf0, 0x9f)],
])('rejects interrupted streams with %s', async (_name, wire) => {
  serve(wire)
  const receive = vi.fn()
  await expect(streamPost('/ai/chat/stream', {}, receive)).rejects.toMatchObject({
    state: 'interrupted',
  })
  expect(receive.mock.calls.some(([frame]) => frame.type === 'done')).toBe(false)
})

it('preserves repeated unlabelled legacy deltas and the terminal error callback', async () => {
  const delta = 'data: {"type":"delta","text":"哈"}\n\n'
  serve(delta + delta + 'data: {"type":"error","state":"truncated"}')
  const receive = vi.fn()
  await streamPost('/ai/chat/stream', {}, receive)
  expect(receive.mock.calls.map(([frame]) => frame.type)).toEqual(['delta', 'delta', 'error'])
})
