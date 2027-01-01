// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { useAuthStore } from '../src/stores/auth'
import AdminManualOrdersView from '../src/views/AdminManualOrdersView.vue'

const base = '/api/v1/admin/commerce/manual-orders'
const slot = 'yanshi:pending-gift:7'
const unknown = { code: 40401, detail: 'gift_receipt_unverified', message: '无法核实赠送回执' }
const legacy = { code: 40401, detail: '', message: '赠送回执不存在' }
const conflict = { code: 40901, detail: 'gift_receipt_inconsistent' }
const response = (status, value) => new Response(JSON.stringify(value), { status })
const ok = (data) => response(200, { code: 0, data })
let view

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  useAuthStore().user = { id: 7, role: 'admin' }
  vi.stubGlobal('navigator', { locks: { request: async (name, options, run) => run({ name }) } })
})
afterEach(() => {
  view?.unmount()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

// 只替换传输层，连同真实 HTTP 解包及页面的授权状态一起验证。
async function submit(probe, postStatus = 409) {
  const posts = []
  const lookups = []
  let receipt = () => response(409, conflict)
  vi.stubGlobal('fetch', async (url, options) => {
    if (url === base) return ok([])
    if (url === '/api/v1/admin/members') return ok([{ id: 42, nickname: '测试用户' }])
    if (url === '/api/v1/admin/commerce/products')
      return ok([{ sku: 'month', title: '月卡', kind: 'membership', version: 3, active: true }])
    if (url.startsWith(base + '/gift/') && options.method === 'GET') {
      lookups.push(url)
      return lookups.length === 1 ? probe : receipt()
    }
    if (url === base + '/gift' && options.method === 'POST') {
      posts.push(JSON.parse(options.body))
      return response(postStatus, postStatus === 409 ? conflict : {})
    }
    throw new Error('意外请求 ' + url)
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: AdminManualOrdersView }],
  })
  await router.push('/')
  view = mount(AdminManualOrdersView, { global: { plugins: [router] } })
  await flushPromises()
  const selects = view.findAll('.gift-form select')
  await selects[0].setValue('42')
  await selects[1].setValue('month')
  const click = async () => {
    await view.get('.gift-form button').trigger('click')
    await flushPromises()
  }
  await click()
  return {
    posts,
    lookups,
    query: async (reply) => {
      receipt = reply
      await click()
    },
  }
}

it.each([unknown, legacy])(
  '首次授权仅探测新 UUID，提交后 409 和 404 均不解除待核 %j',
  async (probe) => {
    const { posts, lookups, query } = await submit(response(404, probe))
    expect(posts).toHaveLength(1)
    const [body] = posts
    expect(body).toMatchObject({ user_id: 42, sku: 'month', expected_version: 3 })
    const url = base + '/gift/' + body.request_id + '?user_id=42'
    expect(lookups).toEqual([url, url])
    for (const reply of [
      () => response(404, unknown),
      () => response(404, legacy),
      () => ok({ ...body, status: 'confirmed', order_no: 'G-1' }),
    ]) {
      await query(reply)
      expect(JSON.parse(localStorage.getItem(slot)).request_id).toBe(body.request_id)
      expect(view.findAll('.gift-form button')).toHaveLength(1)
      expect(view.find('.gift-form select').exists()).toBe(false)
    }
    await query(() => ok({ ...body, status: 'fulfilled', order_no: 'G-1' }))
    expect(view.text()).toContain('原赠送订单 G-1')
    expect(localStorage.getItem(slot)).toBeNull()
    expect(lookups.every((item) => item === url)).toBe(true)
    expect(posts).toHaveLength(1)
  },
)

it.each([
  [404, { code: 40401, message: '通用错误' }],
  [404, { ...legacy, detail: 'other' }],
  [404, { ...unknown, code: 40402 }],
  [403, unknown],
  [409, conflict],
  [200, { code: 0, data: {} }],
])('不确定能力时不发放 %i %j', async (status, payload) => {
  const { posts, lookups } = await submit(response(status, payload))
  expect(lookups).toHaveLength(1)
  expect(posts).toHaveLength(0)
  expect(localStorage.getItem(slot)).toBeNull()
})

it('POST 返回 401 不自动重发赠送', async () => {
  const refresh = vi.spyOn(useAuthStore(), 'tryRefresh').mockResolvedValue(true)
  const { posts, lookups } = await submit(response(404, legacy), 401)
  expect(posts).toHaveLength(1)
  expect(refresh).not.toHaveBeenCalled()
  expect(lookups).toHaveLength(2)
  expect(JSON.parse(localStorage.getItem(slot)).request_id).toBe(posts[0].request_id)
})

function denial(body, changes = {}) {
  const { request_id, sku, expected_version, user_id } = body
  return {
    request_id,
    sku,
    expected_version,
    user_id,
    status: 'not_issued',
    reason: 'version_changed',
    order_no: null,
    ...changes,
  }
}

const closeButton = () => view.find('[data-testid="close-unissued-gift"]')

it.each(['version_changed', 'permanent_member', 'unavailable'])(
  '只有核对后再次查到相同拒绝回执才结案 %s',
  async (reason) => {
    const { posts, lookups, query } = await submit(response(404, unknown))
    const original = posts[0]
    const receipt = denial(original, { reason })
    expect(JSON.parse(localStorage.getItem(slot))).toEqual({
      request_id: original.request_id,
      user_id: 42,
      sku: 'month',
      expected_version: 3,
    })
    expect(closeButton().exists()).toBe(false)
    await query(() => ok(receipt))
    expect(view.text()).toContain('未发放')
    expect(localStorage.getItem(slot)).not.toBeNull()
    await closeButton().trigger('click')
    await flushPromises()
    expect(localStorage.getItem(slot)).toBeNull()
    expect(lookups).toHaveLength(4)
    expect(lookups.every((u) => u.endsWith(original.request_id + '?user_id=42'))).toBe(true)
    expect(posts).toHaveLength(1)
    expect(view.findAll('.gift-form select').map((s) => s.element.value)).toEqual(['', ''])
  },
)

it('拒绝回执证据不足、非 200、业务失败或核对时回执失效，都不能解除原授权', async () => {
  const { posts, query } = await submit(response(404, unknown))
  const receipt = denial(posts[0])
  await query(() => ok(receipt))
  expect(closeButton().exists()).toBe(true)
  for (const change of [
    { request_id: crypto.randomUUID() },
    { user_id: 43 },
    { sku: 'other' },
    { expected_version: 4 },
    { expected_version: '3' },
    { expected_version: undefined },
    { reason: 'other' },
    { reason: 'toString' },
    { order_no: undefined },
    { order_no: 'G' },
    { status: 'failed' },
  ]) {
    await query(() => ok({ ...receipt, ...change }))
    expect(closeButton().exists()).toBe(false)
  }
  for (const reply of [
    () => response(202, { code: 0, data: receipt }),
    () => response(200, { code: 40901, data: receipt }),
    () => response(404, unknown),
    () => response(409, conflict),
  ]) {
    await query(reply)
    expect(closeButton().exists()).toBe(false)
  }
  const getReceipt = vi
    .fn()
    .mockResolvedValueOnce(ok(receipt))
    .mockResolvedValueOnce(response(404, unknown))
  await query(getReceipt)
  await closeButton().trigger('click')
  await flushPromises()
  expect(closeButton().exists()).toBe(false)
  expect(JSON.parse(localStorage.getItem(slot)).request_id).toBe(posts[0].request_id)
  expect(posts).toHaveLength(1)
})

it('老记录不能从当前目录补版本，管理员切换后不得沿用此前的结案依据', async () => {
  const { posts, query } = await submit(response(404, unknown))
  const auth = useAuthStore()
  await query(() => ok(denial(posts[0])))
  expect(closeButton().exists()).toBe(true)
  auth.user = { id: 8, role: 'admin' }
  await flushPromises()
  expect(closeButton().exists()).toBe(false)
  const { request_id, sku, user_id } = posts[0]
  localStorage.setItem(slot, JSON.stringify({ request_id, sku, user_id }))
  auth.user = { id: 7, role: 'admin' }
  await flushPromises()
  await query(() => ok(denial(posts[0])))
  expect(closeButton().exists()).toBe(false)
  expect(JSON.parse(localStorage.getItem(slot)).request_id).toBe(request_id)
  expect(posts).toHaveLength(1)
})
