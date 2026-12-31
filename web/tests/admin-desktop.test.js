// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'
import AdminView from '../src/views/AdminView.vue'
import { adminApi } from '../src/api'
vi.mock('vue-router', () => ({
  useRouter: () => ({ back: vi.fn(), push: vi.fn(), replace: vi.fn() }),
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ isAdmin: true, user: { id: 1 } }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/api', () => ({
  adminApi: {
    renewalReceipt: vi.fn(),
    updateMember: vi.fn(),
    overview: vi.fn(),
    members: vi.fn(),
    invites: vi.fn(),
    announcements: vi.fn(),
  },
  inspirationApi: {},
}))
let wrapper
beforeEach(() => {
  sessionStorage.clear()
  adminApi.renewalReceipt
    .mockReset()
    .mockRejectedValue({ status: 404, code: 40401, message: '续期回执不存在' })
  adminApi.overview.mockResolvedValue({ member_count: 25 })
  adminApi.members.mockResolvedValue(
    Array.from({ length: 25 }, (_, i) => ({
      id: i + 1,
      vip_until: null,
      vip_permanent: false,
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

async function openRenewal() {
  adminApi.updateMember.mockReset()
  wrapper = mount(AdminView, {
    global: { stubs: { RouterLink: true, BlobImage: true, CopyFallback: true } },
  })
  await flushPromises()
  await wrapper.findAll('.tabs button')[1].trigger('click')
  await wrapper.findAll('.member-row button[title="会员调整"]')[1].trigger('click')
  await wrapper
    .findAll('.seg button')
    .find((button) => button.text() === '续期')
    .trigger('click')
  await wrapper.get('input[placeholder="如：研友续期一个月"]').setValue('测试续期操作')
  return wrapper.get('.sheet .btn-primary')
}

it('重复确认只提交一次，核对中锁定表单和遮罩', async () => {
  const confirm = await openRenewal()
  let finish
  adminApi.updateMember.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  await Promise.all([confirm.trigger('click'), confirm.trigger('click')])
  await flushPromises()
  await wrapper.get('.mask').trigger('click')
  expect(wrapper.get('.vip-fields').element.disabled).toBe(true)
  expect(adminApi.updateMember).toHaveBeenCalledExactlyOnceWith(2, {
    vip_action: 'renew',
    request_id: expect.stringMatching(/^[0-9a-f-]{36}$/),
    expected_vip_until: null,
    expected_vip_permanent: false,
    vip_days: 30,
    note: '测试续期操作',
  })
  finish({
    renewal: {
      request_id: adminApi.updateMember.mock.calls[0][1].request_id,
      user_id: 2,
      renewed_until: '2030-01-01T00:00:00Z',
    },
    id: 2,
    nickname: '成员2',
    is_vip: true,
  })
  await flushPromises()
  expect(wrapper.find('.sheet').exists()).toBe(false)
})

it('旧期限已变或天数为空时不发出续期请求', async () => {
  const confirm = await openRenewal()
  const input = wrapper.get('.vip-fields input[type=number]')
  await input.setValue('')
  await confirm.trigger('click')
  await flushPromises()
  expect(adminApi.updateMember).not.toHaveBeenCalled()
  await input.setValue('30')
  adminApi.members.mockResolvedValueOnce([{ id: 2, vip_permanent: true }])
  await confirm.trigger('click')
  await flushPromises()
  expect(wrapper.get('.vip-current').text()).toContain('永久')
  expect(adminApi.updateMember).not.toHaveBeenCalled()
})

it('核对期间离开页面不再提交续期', async () => {
  const confirm = await openRenewal()
  let release
  adminApi.members.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        release = resolve
      }),
  )
  await confirm.trigger('click')
  wrapper.unmount()
  wrapper = null
  release([{ id: 2 }])
  await flushPromises()
  expect(adminApi.updateMember).not.toHaveBeenCalled()
})

it('续期回执丢失后退出提交表单并重读状态，不自动重放', async () => {
  const confirm = await openRenewal()
  const count = adminApi.members.mock.calls.length
  adminApi.renewalReceipt
    .mockRejectedValueOnce({ status: 404, code: 40401, message: '续期回执不存在' })
    .mockImplementationOnce(async (id, key) => ({
      request_id: key,
      user_id: id,
      renewed_until: '2030-01-01T00:00:00Z',
    }))
  adminApi.updateMember.mockRejectedValueOnce(new Error('网络中断'))
  await confirm.trigger('click')
  await flushPromises()
  expect(adminApi.updateMember).toHaveBeenCalledTimes(1)
  expect(adminApi.members).toHaveBeenCalledTimes(count + 2)
  expect(wrapper.find('.sheet').exists()).toBe(false)
})

it('刷新后仅回查原续期 UUID，未查到及错人回执均不解锁', async () => {
  const confirm = await openRenewal()
  adminApi.updateMember.mockRejectedValueOnce(new Error('断网'))

  await confirm.trigger('click')
  await flushPromises()
  const key = adminApi.updateMember.mock.calls[0][1].request_id
  expect(sessionStorage.getItem('yanshi:renewal:1:2')).toBe(key)
  wrapper.unmount()
  wrapper = mount(AdminView, {
    global: { stubs: { RouterLink: true, BlobImage: true, CopyFallback: true } },
  })
  await flushPromises()
  await wrapper.findAll('.tabs button')[1].trigger('click')
  await wrapper.findAll('.member-row button[title="会员调整"]')[1].trigger('click')
  expect(wrapper.get('.sheet').text()).not.toContain('确认调整')
  adminApi.renewalReceipt.mockResolvedValueOnce({
    request_id: key,
    user_id: 3,
    renewed_until: '2030-01-01T00:00:00Z',
  })
  await wrapper.get('.sheet .btn-primary').trigger('click')
  await flushPromises()
  expect(adminApi.renewalReceipt).toHaveBeenLastCalledWith(2, key)
  expect(sessionStorage.getItem('yanshi:renewal:1:2')).toBe(key)
  expect(adminApi.updateMember).toHaveBeenCalledTimes(1)
})
it('提交时旧状态冲突，必须重读成员后重新授权', async () => {
  const confirm = await openRenewal()
  adminApi.updateMember.mockRejectedValueOnce({ status: 409, message: '期限变化' })
  await confirm.trigger('click')
  await flushPromises()
  expect(sessionStorage.getItem('yanshi:renewal:1:2')).toBeNull()
  expect(wrapper.find('.sheet').exists()).toBe(false)
  expect(adminApi.renewalReceipt).toHaveBeenCalledTimes(1)
})

it.each([{ status: 404, code: 40401, message: '资源不存在' }, { status: 403 }, new Error('离线')])(
  '旧版或未知服务不提交续期 %j',
  async (error) => {
    const confirm = await openRenewal()
    adminApi.renewalReceipt.mockRejectedValueOnce(error)
    await confirm.trigger('click')
    await flushPromises()
    expect(adminApi.updateMember).not.toHaveBeenCalled()
    expect(sessionStorage.getItem('yanshi:renewal:1:2')).toBeNull()
    expect(wrapper.get('.vip-fields').element.disabled).toBe(false)
  },
)
