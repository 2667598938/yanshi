// @vitest-environment happy-dom
// P4 回归：资料外链聚合（只存外部链接字符串，不存文件本体）；管理后台入口收敛后仍全部可达。
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'

const authState = vi.hoisted(() => ({
  isVip: true,
  isAdmin: true,
  user: { id: 1, nickname: '管理员' },
}))
const apiState = vi.hoisted(() => ({ resourceGet: vi.fn() }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => authState }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/composables/useClipboard', () => ({
  useClipboard: () => ({ copy: vi.fn(), manualCopy: { value: null } }),
}))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: vi.fn(), askInput: vi.fn() }))
vi.mock('../src/api', () => ({
  resourceApi: {
    get: (...a) => apiState.resourceGet(...a),
    create: vi.fn(),
    update: vi.fn(),
  },
  adminApi: {
    overview: vi.fn(),
    members: vi.fn(),
    invites: vi.fn(),
    announcements: vi.fn(),
    requests: vi.fn(),
    reviewRequest: vi.fn(),
    revokeRequest: vi.fn(),
    createInvite: vi.fn(),
    deleteInvite: vi.fn(),
    createMember: vi.fn(),
    updateMember: vi.fn(),
    resetMemberPassword: vi.fn(),
    createAnnouncement: vi.fn(),
    deleteAnnouncement: vi.fn(),
    updateAnnouncement: vi.fn(),
  },
  inspirationApi: {
    adminList: vi.fn().mockResolvedValue([]),
    adminReview: vi.fn().mockResolvedValue({}),
    takedown: vi.fn().mockResolvedValue({}),
  },
}))
vi.mock('../src/sync/community', () => ({ queueFavorite: vi.fn() }))
vi.mock('../src/sync/engine', () => ({ scheduleSync: vi.fn() }))

import ResourceEditView from '../src/views/ResourceEditView.vue'
import ResourceDetailView from '../src/views/ResourceDetailView.vue'
import AdminView from '../src/views/AdminView.vue'
import { adminApi } from '../src/api'

const Dummy = { template: '<div/>' }
async function mountWithRouter(comp, path, stubs = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: Dummy },
      { path: '/me', component: Dummy },
      { path: '/vip', component: Dummy },
      { path: '/resources', component: Dummy },
      { path: '/resources/edit', component: Dummy },
      { path: '/resources/edit/:id', component: Dummy },
      { path: '/resources/:id', component: Dummy },
      { path: '/admin', component: Dummy },
      { path: '/admin/resources', component: Dummy },
      { path: '/admin/email-jobs', component: Dummy },
      { path: '/admin/operations', component: Dummy },
      { path: '/rooms', component: Dummy },
    ],
  })
  await router.push(path)
  await router.isReady()
  const wrapper = mount(comp, { global: { plugins: [router], stubs } })
  await flushPromises()
  return { wrapper, router }
}

let wrapper
let router
beforeEach(() => {
  vi.clearAllMocks()
  authState.isVip = true
  authState.isAdmin = true
  apiState.resourceGet.mockResolvedValue({
    id: 5,
    title: '英语真题',
    url: 'https://pan.quark.cn/s/abc123',
    code: 'x7k2',
    category: '英语',
    intro: '真题合集',
    masked: false,
    can_edit: true,
    can_delete: true,
    owner: { id: 1, nickname: '管理员' },
    like_count: 0,
    favorited: false,
    review_status: 'approved',
  })
  adminApi.overview.mockResolvedValue({
    member_count: 3,
    vip_count: 1,
    room_member_count: 2,
    online_count: 1,
    attachment_bytes: 2048,
    record_count: 10,
  })
  adminApi.members.mockResolvedValue([])
  adminApi.invites.mockResolvedValue([])
  adminApi.announcements.mockResolvedValue([])
  adminApi.requests.mockResolvedValue([])
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  router = undefined
})

it('发布资料：外链字段明确标注“外部网盘链接”，并说明站内不存文件', async () => {
  ;({ wrapper, router } = await mountWithRouter(ResourceEditView, '/resources/edit', {
    BlobImage: true,
  }))
  expect(wrapper.text()).toContain('外部网盘链接')
  expect(wrapper.text()).toContain('站内不存储文件')
})

it('资料详情：链接区明确标注“外部网盘链接”，并说明站内不存文件', async () => {
  ;({ wrapper, router } = await mountWithRouter(ResourceDetailView, '/resources/5', {
    BlobImage: true,
    CopyFallback: true,
  }))
  expect(apiState.resourceGet).toHaveBeenCalledWith(5)
  expect(wrapper.text()).toContain('外部网盘链接')
  expect(wrapper.text()).toContain('站内不存储文件')
  expect(wrapper.text()).toContain('https://pan.quark.cn/s/abc123')
})

it('管理后台：快捷入口不再叫“好友房间”，5 个管理分类与 4 个快捷入口仍全部可达', async () => {
  ;({ wrapper, router } = await mountWithRouter(AdminView, '/admin', {
    BlobImage: true,
    CopyFallback: true,
  }))
  const text = wrapper.text()
  expect(text).not.toContain('好友房间')
  expect(text).toContain('一起学')
  for (const label of ['邀请码', '成员', '功能审批', '励志内容审核', '公告']) {
    expect(text).toContain(label)
  }
  // 4 个快捷入口都在
  const subnav = wrapper.find('.admin-subnav')
  expect(subnav.text()).toContain('一起学')
  expect(subnav.text()).toContain('资料审核')
  expect(subnav.text()).toContain('通知邮件任务')
  expect(subnav.text()).toContain('设置、日志与运行状态')
  // 每个分类点开都能正常渲染（不报错、列表区存在）
  const tabs = wrapper.findAll('.tabs button')
  expect(tabs).toHaveLength(5)
  for (let i = 1; i < tabs.length; i++) {
    await tabs[i].trigger('click')
    await flushPromises()
  }
  expect(wrapper.find('.admin-list-tools').exists()).toBe(true)
  // 概览里房间成员口径也跟“一起学”一致
  expect(wrapper.text()).toContain('一起学房间成员')
})

it('管理后台：公告发布框文案不再写“四名成员”，改为全体成员可见', async () => {
  ;({ wrapper, router } = await mountWithRouter(AdminView, '/admin', {
    BlobImage: true,
    CopyFallback: true,
  }))
  expect(wrapper.text()).not.toContain('四名成员')
  const tabs = wrapper.findAll('.tabs button')
  await tabs[4].trigger('click')
  const publish = wrapper.findAll('button').find((b) => b.text().includes('发布公告'))
  await publish.trigger('click')
  const ta = wrapper.find('.sheet textarea')
  expect(ta.attributes('placeholder')).toContain('全体成员可见')
})

it('成员管理仅说明本人找回，不能输入或指定他人的登入密码', async () => {
  ;({ wrapper, router } = await mountWithRouter(AdminView, '/admin', {
    BlobImage: true,
    CopyFallback: true,
  }))
  await wrapper
    .findAll('.tabs button')
    .find((b) => b.text().includes('成员'))
    .trigger('click')
  expect(wrapper.text()).toContain('请本人在登录页选择“忘记密码”')
  expect(wrapper.find('[title="重置密码"]').exists()).toBe(false)
  expect(wrapper.find('input[type="password"]').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('直接创建账号')
})
