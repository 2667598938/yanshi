// @vitest-environment happy-dom
// P4 回归：房间概念合并为一个“一起学”；社区与资料空态有明确引导。
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'

const authState = vi.hoisted(() => ({
  isVip: false,
  isAdmin: false,
  user: { id: 1, nickname: '我' },
}))
const apiState = vi.hoisted(() => ({
  postList: vi.fn(),
  resourceList: vi.fn(),
  resourceMine: vi.fn(),
  postCache: vi.fn(),
  favoriteRows: vi.fn(),
  pullMirrors: vi.fn(),
  cacheGet: vi.fn(),
  cachePut: vi.fn(),
}))
vi.mock('../src/stores/auth', async () => {
  const { reactive } = await import('vue')
  const auth = reactive(authState)
  return { useAuthStore: () => auth }
})
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => ({}) }))
vi.mock('../src/stores/notifications', () => ({ useNotificationsStore: () => ({ unread: 0 }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/api', () => ({
  postApi: { list: (...a) => apiState.postList(...a) },
  resourceApi: {
    list: (...a) => apiState.resourceList(...a),
    mine: (...a) => apiState.resourceMine(...a),
  },
  roomApi: { list: vi.fn().mockResolvedValue([]) },
  publicApi: { config: vi.fn().mockResolvedValue({}) },
  adminApi: {},
  inspirationApi: {},
}))
vi.mock('../src/sync/community', () => ({
  pendingPosts: vi.fn().mockResolvedValue([]),
  queuePost: vi.fn(),
  cachedPosts: () => apiState.postCache(),
  pullCommunityMirrors: () => apiState.pullMirrors(),
  favoriteRows: () => apiState.favoriteRows(),
  SYNCED_EVENT: 'yanshi-synced',
}))
vi.mock('../src/sync/engine', () => ({ scheduleSync: vi.fn() }))
vi.mock('../src/db', () => {
  const db = { kv: { put: apiState.cachePut, get: apiState.cacheGet } }
  return { db, localAccountScope: () => ({ db, isCurrent: () => true }) }
})

import { routes } from '../src/router/index.js'
import TabBar from '../src/components/TabBar.vue'
import DesktopNav from '../src/components/DesktopNav.vue'
import MeView from '../src/views/MeView.vue'
import PostsView from '../src/views/PostsView.vue'
import ResourcesView from '../src/views/ResourcesView.vue'
import { useAuthStore } from '../src/stores/auth'

const Dummy = { template: '<div/>' }
async function mountWithRouter(comp, path = '/rooms', stubs = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: Dummy },
      { path: '/stats', component: Dummy },
      { path: '/review', redirect: '/stats' },
      { path: '/companion', redirect: '/rooms' },
      { path: '/focus', component: Dummy },
      { path: '/rooms', component: Dummy },
      { path: '/rooms/:id', component: Dummy },
      { path: '/group', component: Dummy },
      { path: '/me', component: Dummy },
      { path: '/me/:id', component: Dummy },
      { path: '/ai', component: Dummy },
      { path: '/vip', component: Dummy },
      { path: '/resources', component: Dummy },
      { path: '/resources/edit', component: Dummy },
      { path: '/posts', component: Dummy },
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
  authState.user = { id: 1, nickname: '我' }
  apiState.postList.mockResolvedValue([])
  apiState.resourceList.mockResolvedValue([])
  apiState.resourceMine.mockResolvedValue([])
  apiState.postCache.mockResolvedValue([])
  apiState.favoriteRows.mockResolvedValue([])
  apiState.pullMirrors.mockResolvedValue(undefined)
  apiState.cacheGet.mockResolvedValue(undefined)
  apiState.cachePut.mockResolvedValue(undefined)
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  router = undefined
})

function pendingResponse() {
  let resolve
  const promise = new Promise((done) => {
    resolve = done
  })
  return { promise, resolve }
}

function clickButton(text) {
  return wrapper
    .findAll('button')
    .find((button) => button.text() === text)
    .trigger('click')
}

it('路由：/group 重定向到 /rooms，/room 与 /rooms 标题都是“一起学”', () => {
  const group = routes.find((r) => r.path === '/group')
  expect(group).toBeDefined()
  expect(group.redirect).toBe('/rooms')
  expect(group.component).toBeUndefined()
  const companion = routes.find((r) => r.path === '/companion')
  expect(companion.redirect).toBe('/rooms')
  for (const path of ['/room', '/rooms', '/rooms/:id']) {
    const r = companion.children.find((x) => x.path === path)
    expect(r?.meta?.title).toBe('一起学')
  }
  expect(routes.find((r) => r.path === '/group/admission').redirect).toBe('/rooms')
})

it('移动底栏保留伴学入口和专注按钮，AI 作为独立一级入口', async () => {
  ;({ wrapper, router } = await mountWithRouter(TabBar))
  const links = wrapper.findAll('a')
  expect(links.map((link) => link.text())).toEqual(['今日', '复盘', '专注', '伴学', 'AI', '我的'])
  expect(links[2].attributes('href')).toBe('/focus')
  expect(links[2].find('.tab-fab').exists()).toBe(true)
  expect(links[3].attributes('href')).toBe('/companion')
  expect(links[4].attributes('href')).toBe('/ai')
})

it('桌面导航保留统一的伴学入口，AI 助教拥有独立入口', async () => {
  ;({ wrapper, router } = await mountWithRouter(DesktopNav))
  expect(wrapper.findAll('nav a').map((link) => link.text())).toEqual([
    '今日首页',
    '专注与模考',
    '复盘与真题',
    '伴学与资料',
    'AI 助教',
    '我的与复试调剂工作台',
  ])
  expect(wrapper.get('a[href="/companion"]').text()).toBe('伴学与资料')
  expect(wrapper.get('a[href="/ai"]').text()).toBe('AI 助教')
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

it('资料切换筛选后，迟到的旧列表不能覆盖当前筛选结果', async () => {
  const previous = pendingResponse()
  apiState.resourceList
    .mockReturnValueOnce(previous.promise)
    .mockResolvedValueOnce([{ id: 2, title: '当前数学资料' }])
  ;({ wrapper } = await mountWithRouter(ResourcesView, '/resources'))
  await clickButton('数学')
  await flushPromises()
  expect(apiState.resourceList).toHaveBeenLastCalledWith({ category: '数学' })
  expect(wrapper.text()).toContain('当前数学资料')
  previous.resolve([{ id: 1, title: '旧的全部资料' }])
  await flushPromises()
  expect(wrapper.text()).not.toContain('旧的全部资料')
  expect(wrapper.text()).toContain('当前数学资料')
})

it('资料新标签加载失败时清除旧标签结果，并允许重试当前标签', async () => {
  apiState.resourceList.mockResolvedValueOnce([{ id: 1, title: '旧标签资料' }])
  apiState.resourceMine
    .mockRejectedValueOnce(new Error('资料服务暂不可用'))
    .mockResolvedValueOnce([{ id: 2, title: '本人已发布资料' }])
  ;({ wrapper } = await mountWithRouter(ResourcesView, '/resources'))
  expect(wrapper.text()).toContain('旧标签资料')
  await clickButton('我发布的')
  await flushPromises()
  expect(wrapper.text()).not.toContain('旧标签资料')
  expect(wrapper.text()).toContain('资料服务暂不可用')
  await clickButton('重新加载')
  await flushPromises()
  expect(wrapper.text()).toContain('本人已发布资料')
})

it('离开资料收藏时忽略迟到镜像，同时保留真实离线收藏回退', async () => {
  const mirror = pendingResponse()
  apiState.pullMirrors.mockReturnValueOnce(mirror.promise)
  ;({ wrapper, router } = await mountWithRouter(ResourcesView, '/resources?tab=fav'))
  await router.push('/rooms')
  mirror.resolve()
  await flushPromises()
  expect(apiState.favoriteRows).not.toHaveBeenCalled()
  expect(apiState.cachePut).not.toHaveBeenCalled()
  wrapper.unmount()

  apiState.pullMirrors.mockRejectedValueOnce(new Error('offline'))
  apiState.cacheGet.mockResolvedValueOnce({ value: [{ id: 3, title: '离线收藏' }] })
  ;({ wrapper } = await mountWithRouter(ResourcesView, '/resources?tab=fav'))
  expect(wrapper.text()).toContain('离线收藏')
})

it('切换到我的动态后，迟到的公共动态不会出现在当前标签', async () => {
  const previous = pendingResponse()
  apiState.postList.mockReturnValueOnce(previous.promise)
  apiState.postCache.mockResolvedValueOnce([{ id: 2, content: '我的动态结果' }])
  ;({ wrapper } = await mountWithRouter(PostsView, '/posts', { BlobImage: true }))
  await clickButton('我的帖子')
  await flushPromises()
  expect(wrapper.text()).toContain('我的动态结果')
  previous.resolve([{ id: 1, content: '过期公共动态' }])
  await flushPromises()
  expect(wrapper.text()).not.toContain('过期公共动态')
  expect(wrapper.text()).toContain('我的动态结果')
})

it('动态账号切换时，不接收旧账号请求的结果', async () => {
  const previous = pendingResponse()
  apiState.postList
    .mockReturnValueOnce(previous.promise)
    .mockResolvedValueOnce([{ id: 2, content: '当前账号结果' }])
  ;({ wrapper } = await mountWithRouter(PostsView, '/posts', { BlobImage: true }))
  useAuthStore().user = { id: 2 }
  await flushPromises()
  expect(wrapper.text()).toContain('当前账号结果')
  previous.resolve([{ id: 1, content: '旧账号结果' }])
  await flushPromises()
  expect(wrapper.text()).not.toContain('旧账号结果')
})

it('分类按下状态和筛选空结果可见，清除后回到原始资料空态', async () => {
  apiState.resourceList.mockResolvedValue([])
  ;({ wrapper } = await mountWithRouter(ResourcesView, '/resources'))
  const category = wrapper.get('[role="group"][aria-label="资料分类"]')
  const math = category.findAll('button').find((b) => b.text() === '数学')
  await math.trigger('click')
  await flushPromises()
  expect(math.attributes('aria-pressed')).toBe('true')
  expect(wrapper.text()).toContain('没有找到匹配的资料')
  expect(wrapper.text()).not.toContain('发布第一份资料')
  await clickButton('清除筛选')
  await flushPromises()
  expect(category.findAll('button')[0].attributes('aria-pressed')).toBe('true')
  expect(wrapper.get('[aria-label="搜索资料标题或简介"]').element.value).toBe('')
})
