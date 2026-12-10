// 回归：adminSegmentApi.disable 曾调用不存在的 http.delete（封装只有 del），
// 管理员停用分群必崩。行为测试 + 全仓静态扫描同类不存在的方法调用。
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { beforeEach, expect, it, vi } from 'vitest'
import { adminSegmentApi } from '../src/api/index'
import { http } from '../src/api/http'

const auth = vi.hoisted(() => ({
  user: { id: 1 },
  accessToken: 'token',
  canRefresh: false,
  tryRefresh: vi.fn(),
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => auth }))
beforeEach(() => {
  auth.user = { id: 1 }
  auth.accessToken = 'token'
})

it('停用分群走 DELETE /admin/segments/:id', async () => {
  const fetch = vi
    .fn()
    .mockResolvedValue(
      new Response(JSON.stringify({ code: 0, data: {}, message: 'ok' }), { status: 200 }),
    )
  vi.stubGlobal('fetch', fetch)
  await adminSegmentApi.disable(7)
  expect(fetch.mock.calls[0][0]).toBe('/api/v1/admin/segments/7')
  expect(fetch.mock.calls[0][1].method).toBe('DELETE')
})

it('src 内所有 http.<method> 调用都存在于封装上', () => {
  const allowed = new Set(Object.keys(http))
  const offenders = []
  const walk = (dir) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const path = join(dir, entry.name)
      if (entry.isDirectory()) walk(path)
      else if (/\.(js|vue)$/.test(entry.name)) {
        const source = readFileSync(path, 'utf8')
        for (const match of source.matchAll(/\bhttp\.([A-Za-z]+)\s*\(/g)) {
          if (!allowed.has(match[1])) offenders.push(`${path}: http.${match[1]}`)
        }
      }
    }
  }
  walk(join(process.cwd(), 'src'))
  expect(offenders).toEqual([])
})
