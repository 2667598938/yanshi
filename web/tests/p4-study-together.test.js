// @vitest-environment happy-dom
// P4 回归：房间概念合并为一个“一起学”；社区与资料空态有明确引导。
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'

const authState = vi.hoisted(() => ({ isVip: false, isAdmin: false, user: { id: 1, nickname: '我' } }))
const apiState = vi.hoisted(() => ({
  postList: vi.fn(), resourceList: vi.fn(), resourceMine: vi.fn(),
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => authState }))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => ({}) }))
vi.mock('../src/stores/notifications', () => ({ useNotificationsStore: () => ({ unread: 0 }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/api', () => ({
  postApi: { list: (...a) => apiState.postList(...a) },
  resourceApi: { list: (...a) => apiState.resourceList(...a), mine: (...a) => apiState.resourceMine(...a) },
  roomApi: { list: vi.fn().mockResolvedValue([]) },
  publicApi: { config: vi.fn().mockResolvedValue({}) },
  adminApi: {},
  inspirationApi: {},
}))
vi.mock('../src/sync/community', () => ({
  pendingPosts: vi.fn().mockResolvedValue([]),
  queuePost: vi.fn(),
  cachedPosts: vi.fn().mockResolvedValue([]),
  pullCommunityMirrors: vi.fn().mockResolvedValue(undefined),
  favoriteRows: vi.fn().mockResolvedValue([]),
  SYNCED_EVENT: 'yanshi-synced',
}))
vi.mock('../src/sync/engine', () => ({ scheduleSync: vi.fn() }))
vi.mock('../src/db', () => ({ db: { kv: { put: vi.fn().mockResolvedValue(undefined), get: vi.fn().mockResolvedValue(undefined) } } }))

import { routes } from '../src/router/index.js'
import TabBar from '../src/components/TabBar.vue'
import DesktopNav from '../src/components/DesktopNav.vue'
import MeView from '../src/views/MeView.vue'
import PostsView from '../src/views/PostsView.vue'
import ResourcesView from '../src/views/ResourcesView.vue'

const Dummy = { template: '<div/>' }
async function mountWithRouter(comp, path = '/rooms', stubs = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: Dummy }, { path: '/stats', component: Dummy },
      { path: '/rooms', component: Dummy }, { path: '/rooms/:id', component: Dummy },
      { path: '/group', component: Dummy }, { path: '/me', component: Dummy },
      { path: '/me/:id', component: Dummy }, { path: '/ai', component: Dummy },
      { path: '/vip', component: Dummy }, { path: '/resources', component: Dummy },
      { path: '/resources/edit', component: Dummy }, { path: '/posts', component: Dummy },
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
  authState.isVip = false
  authState.isAdmin = false
  apiState.postList.mockResolvedValue([])
  apiState.resourceList.mockResolvedValue([])
  apiState.resourceMine.mockResolvedValue([])
})
afterEach(() => { wrapper?.unmount(); wrapper = undefined; router = undefined })

it('路由：/group 重定向到 /rooms，/room 与 /rooms 标题都是“一起学”', () => {
  const group = routes.find((r) => r.path === '/group')
  expect(group).toBeDefined()
  expect(group.redirect).toBe('/rooms')
  expect(group.component).toBeUndefined()
  for (const path of ['/room', '/rooms', '/rooms/:id']) {
    const r = routes.find((x) => x.path === path)
    expect(r?.meta?.title).toBe('一起学')
  }
  expect(routes.find((r) => r.path === '/group/admission').redirect).toBe('/rooms')
})

it('底部 TabBar：只有一个“一起学”入口指向 /rooms，不再有“自习室/小组学习”', async () => {
  ;({ wrapper, router } = await mountWithRouter(TabBar))
  const text = wrapper.text()
  expect(text).toContain('一起学')
  expect(text).not.toContain('自习室')
  expect(text).not.toContain('小组学习')
  const links = wrapper.findAll('a').filter((a) => a.text().includes('一起学'))
  expect(links).toHaveLength(1)
  expect(links[0].attributes('href')).toBe('/rooms')
})

it('桌面导航：只有一个“一起学”入口，不再有“小组学习”', async () => {
  ;({ wrapper, router } = await mountWithRouter(DesktopNav))
  const text = wrapper.text()
  expect(text).toContain('一起学')
  expect(text).not.toContain('自习室')
  expect(text).not.toContain('小组学习')
  expect(wrapper.findAll('a[href="/group"]')).toHaveLength(0)
  expect(wrapper.findAll('a[href="/rooms"]')).toHaveLength(1)
})

it('我的页：设置分类叫“一起学”，不再叫“小组与自习室”', async () => {
  ;({ wrapper, router } = await mountWithRouter(MeView, '/me', { ProfileCard: true }))
  const text = wrapper.text()
  expect(text).toContain('一起学')
  expect(text).not.toContain('小组与自习室')
})

it('动态空态：说明这里是什么，并有“发第一条动态”按钮可打开发布框', async () => {
  ;({ wrapper, router } = await mountWithRouter(PostsView, '/posts', { BlobImage: true }))
  expect(wrapper.text()).toContain('发第一条动态')
  expect(wrapper.find('textarea').exists()).toBe(false)
  const btn = wrapper.findAll('button').find((b) => b.text().includes('发第一条动态'))
  expect(btn).toBeDefined()
  await btn.trigger('click')
  expect(wrapper.find('textarea').exists()).toBe(true)
})

it('资料空态：全部资料为空时有“发布第一份资料”按钮，非 VIP 点它先去会员页', async () => {
  ;({ wrapper, router } = await mountWithRouter(ResourcesView, '/resources', { BlobImage: true }))
  expect(wrapper.text()).toContain('发布第一份资料')
  const btn = wrapper.findAll('button').find((b) => b.text().includes('发布第一份资料'))
  expect(btn).toBeDefined()
  await btn.trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/vip')
})

it('资料空态：VIP 点“发布第一份资料”直接进发布页；收藏为空时引导回资料库', async () => {
  authState.isVip = true
  ;({ wrapper, router } = await mountWithRouter(ResourcesView, '/resources', { BlobImage: true }))
  const btn = wrapper.findAll('button').find((b) => b.text().includes('发布第一份资料'))
  await btn.trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/resources/edit')
  // 切到“我的收藏”空态：按钮应引导回资料库，而不是凭空造收藏
  const favTab = wrapper.findAll('.tabs button').find((b) => b.text() === '我的收藏')
  await favTab.trigger('click')
  for (let i = 0; i < 5; i++) await flushPromises()
  expect(wrapper.text()).toContain('去资料库看看')
  const back = wrapper.findAll('button').find((b) => b.text().includes('去资料库看看'))
  await back.trigger('click')
  for (let i = 0; i < 5; i++) await flushPromises()
  expect(wrapper.text()).toContain('发布第一份资料')
})
