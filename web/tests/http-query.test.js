// 复现：http.js 把 query 里 undefined 的值拼成字符串 "undefined" 发出去，
// 后端 int|None 校验失败 → 管理员删他人帖子必定 400（P1-1）。
// 期望：undefined / null 的 query 值直接丢掉，0 / false / '' 保留。
import { beforeEach, it, expect, vi } from 'vitest'
import { http } from '../src/platform/http/client'

const auth = vi.hoisted(() => ({
  user: { id: 1 },
  accessToken: 'token',
  canRefresh: false,
  tryRefresh: vi.fn(),
}))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => auth }))
beforeEach(() => {
  auth.user = { id: 1 }
  auth.accessToken = 'token'
})

function okResponse(body = { code: 0, data: {}, message: 'ok' }) {
  return new Response(JSON.stringify(body), { status: 200 })
}

it('query 里的 undefined 不应拼成 expected_revision=undefined 发出去', async () => {
  const fetch = vi.fn().mockResolvedValue(okResponse())
  vi.stubGlobal('fetch', fetch)
  await http.del('/posts/1', { query: { reason: '内容违规删除', expected_revision: undefined } })
  const url = fetch.mock.calls[0][0]
  expect(url).not.toContain('undefined')
  expect(url).not.toContain('expected_revision')
  expect(url).toContain('reason=')
})

it('query 里的 null 同样应丢掉，0 / false / 空串保留', async () => {
  const fetch = vi.fn().mockResolvedValue(okResponse())
  vi.stubGlobal('fetch', fetch)
  await http.get('/posts', { query: { a: null, b: 0, c: false, d: '', e: 'x' } })
  const url = fetch.mock.calls[0][0]
  expect(url).not.toContain('a=')
  expect(url).toContain('b=0')
  expect(url).toContain('c=false')
  expect(url).toContain('d=')
  expect(url).toContain('e=x')
})

it('带上真实 revision 时应原样发出', async () => {
  const fetch = vi.fn().mockResolvedValue(okResponse())
  vi.stubGlobal('fetch', fetch)
  await http.del('/posts/1', { query: { reason: '内容违规删除', expected_revision: 3 } })
  expect(fetch.mock.calls[0][0]).toContain('expected_revision=3')
})
