// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'
import AdminView from '../src/admin/overview/AdminView.vue'
import { adminApi } from '../src/api'
vi.mock('vue-router', () => ({
  useRouter: () => ({ back: vi.fn(), push: vi.fn(), replace: vi.fn() }),
}))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => ({ isAdmin: true, user: { id: 1 } }) }))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/api', () => ({
  adminApi: {
    updateMember: vi.fn(),
    vipReceipt: vi.fn(),
    overview: vi.fn(),
    members: vi.fn(),
    invites: vi.fn(),
    announcements: vi.fn(),
  },
  inspirationApi: {},
}))
let wrapper
beforeEach(() => {
  adminApi.overview.mockResolvedValue({ member_count: 25 })
  adminApi.members.mockResolvedValue(
    Array.from({ length: 25 }, (_, i) => ({
      id: i + 1,
      nickname: '成员' + (i + 1),
      email: `member${i + 1}@example.com`,
      role: i ? 'member' : 'admin',
      status: 'active',
    })),
  )
  adminApi.invites.mockResolvedValue([])
  adminApi.announcements.mockResolvedValue([])
})
afterEach(() => wrapper?.unmount())
it('成员卡片列表可搜索与分页，账号操作仍使用同一个成员', async () => {
  wrapper = mount(AdminView, {
    global: { stubs: { RouterLink: true, BlobImage: true, CopyFallback: true } },
  })
  await flushPromises()
  await wrapper.findAll('.tabs button')[1].trigger('click')
  expect(wrapper.findAll('.member-row')).toHaveLength(20)
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '下一页')
    .trigger('click')
  expect(wrapper.findAll('.member-row')).toHaveLength(5)
  expect(wrapper.findAll('.member-row')[4].text()).toContain('成员25')
  await wrapper.get('input[type="search"]').setValue('member25@')
  expect(wrapper.findAll('.member-row')).toHaveLength(1)
  expect(wrapper.get('.admin-pagination').text()).toContain('第 1 / 1 页')
  await wrapper.get('.member-row button[title="会员调整"]').trigger('click')
  expect(wrapper.get('.sheet-title').text()).toContain('成员25')
})

it('续期双击只发一次，丢包后原操作复用同一个键', async () => {
  wrapper = mount(AdminView, {
    global: { stubs: { RouterLink: true, BlobImage: true, CopyFallback: true } },
  })
  await flushPromises()
  await wrapper.findAll('.tabs button')[1].trigger('click')
  await wrapper.findAll('.member-row')[1].get('button[title="会员调整"]').trigger('click')
  const button = (text) => wrapper.findAll('button').find((b) => b.text() === text)
  await button('续期').trigger('click')
  await wrapper.get('input[placeholder="如：研友续期一个月"]').setValue('续期事务隔离验证')
  let reject
  adminApi.updateMember.mockImplementationOnce(
    () =>
      new Promise((_ok, fail) => {
        reject = fail
      }),
  )
  const confirm = button('确认调整')
  await confirm.trigger('click')
  await confirm.trigger('click')
  expect(adminApi.updateMember).toHaveBeenCalledTimes(1)
  reject(new Error('网络连接断开'))
  await flushPromises()
  adminApi.vipReceipt.mockResolvedValueOnce({ recorded: false })
  await button('查询上次调整回执').trigger('click')
  await flushPromises()
  expect(adminApi.vipReceipt).toHaveBeenCalledWith(2, adminApi.updateMember.mock.calls[0][2])
  expect(adminApi.updateMember).toHaveBeenCalledTimes(1)
  adminApi.updateMember.mockResolvedValueOnce({ id: 2, nickname: '成员2', is_vip: true })
  await confirm.trigger('click')
  await flushPromises()
  const calls = adminApi.updateMember.mock.calls
  expect(calls[0][2]).toMatch(/^[a-zA-Z0-9_-]{16,100}$/)
  expect(calls[0][3]).toBe('none')
  expect(calls[1]).toEqual(calls[0])
  expect(wrapper.find('.sheet-title').exists()).toBe(false)
})

it('查到已提交的回执后刷新状态，不重发续期', async () => {
  sessionStorage.setItem('yanshi:vip-adjust:1:2', 'existing-key-123456')
  wrapper = mount(AdminView, {
    global: { stubs: { RouterLink: true, BlobImage: true, CopyFallback: true } },
  })
  await flushPromises()
  await wrapper.findAll('.tabs button')[1].trigger('click')
  await wrapper.findAll('.member-row')[1].get('button[title="会员调整"]').trigger('click')
  adminApi.updateMember.mockClear()
  adminApi.vipReceipt.mockResolvedValueOnce({ recorded: true })
  await wrapper.findAll('button').find((b) => b.text() === '查询上次调整回执').trigger('click')
  await flushPromises()
  expect(adminApi.updateMember).not.toHaveBeenCalled()
  expect(sessionStorage.getItem('yanshi:vip-adjust:1:2')).toBeNull()
  expect(wrapper.find('.sheet-title').exists()).toBe(false)
})

it('其他标签已续期时关闭旧表单，刷新列表且不自动重试', async () => {
  wrapper = mount(AdminView, {
    global: { stubs: { RouterLink: true, BlobImage: true, CopyFallback: true } },
  })
  await flushPromises()
  await wrapper.findAll('.tabs button')[1].trigger('click')
  await wrapper.findAll('.member-row')[1].get('button[title="会员调整"]').trigger('click')
  const button = (text) => wrapper.findAll('button').find((b) => b.text() === text)
  await button('续期').trigger('click')
  await wrapper.get('input[placeholder="如：研友续期一个月"]').setValue('异键续期并发验证')
  adminApi.members.mockClear()
  adminApi.updateMember.mockClear().mockRejectedValueOnce({
    status: 412, code: 41201, message: '会员状态已变化',
  })
  await button('确认调整').trigger('click')
  await flushPromises()
  expect(adminApi.members).toHaveBeenCalledTimes(1)
  expect(adminApi.updateMember).toHaveBeenCalledTimes(1)
  expect(wrapper.find('.sheet-title').exists()).toBe(false)
  expect(sessionStorage.getItem('yanshi:vip-adjust:1:2')).toBeNull()
})
