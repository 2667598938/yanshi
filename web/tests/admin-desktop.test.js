// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'
import AdminView from '../src/views/AdminView.vue'
import { adminApi } from '../src/api'
vi.mock('vue-router', () => ({
  useRouter: () => ({ back: vi.fn(), push: vi.fn(), replace: vi.fn() }),
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ isAdmin: true }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/api', () => ({
  adminApi: { overview: vi.fn(), members: vi.fn(), invites: vi.fn(), announcements: vi.fn() },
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

it('待办先于统计，并保留真实零值和缺失值区别', async () => {
  adminApi.overview.mockResolvedValue({ resource_pending: 0 })
  wrapper = mount(AdminView, {
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
        BlobImage: true,
        CopyFallback: true,
      },
    },
  })
  await flushPromises()
  expect(wrapper.get('.work-queue a[href="/admin/resources"]').text()).toContain('0')
  expect(wrapper.get('.work-queue a[href="/admin/support?status=unfinished"]').text()).toContain(
    '未提供',
  )
  expect(wrapper.get('.overview-fold').element.open).toBe(false)
})

it('概览被拒绝时不渲染管理待办或快捷入口', async () => {
  adminApi.overview.mockRejectedValue(Object.assign(new Error('禁止访问'), { status: 403 }))
  wrapper = mount(AdminView, {
    global: { stubs: { RouterLink: true, BlobImage: true, CopyFallback: true } },
  })
  await flushPromises()
  expect(wrapper.get('[role="alert"]').text()).toContain('无权')
  expect(wrapper.find('.work-queue').exists()).toBe(false)
  expect(wrapper.find('.admin-subnav').exists()).toBe(false)
})
