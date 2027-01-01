// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { reactive, nextTick } from 'vue'
import WorkspaceSection from '../src/components/WorkspaceSection.vue'
import { createRouter, createMemoryHistory } from 'vue-router'
import { afterEach, it, expect, vi } from 'vitest'
import DesktopNav from '../src/components/DesktopNav.vue'
import TabBar from '../src/components/TabBar.vue'
import SectionNav from '../src/components/SectionNav.vue'
import AdminNav from '../src/components/AdminNav.vue'
import { sectionFor } from '../src/router/sections'
import { routes } from '../src/router'

const auth = reactive({
  user: { id: 701, daily_goal_min: 60 },
  activatingAccount: false,
  sessionGeneration: 1,
})
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('../src/stores/timer', () => ({
  useTimerStore: () => ({ todayMin: 30, current: { id: 'demo-session' } }),
}))
vi.mock('../src/stores/notifications', () => ({ useNotificationsStore: () => ({ unread: 101 }) }))
vi.mock('../src/stores/learningSettings', () => ({
  useLearningSettingsStore: () => ({ value: {}, load: async () => {} }),
}))
vi.mock('../src/stores/appearance', () => ({
  useAppearanceStore: () => ({ config: { brand_name: '研时' } }),
}))

let wrapper
afterEach(() => wrapper?.unmount())

function routerForMenu(includeAI = true) {
  const placeholder = { template: '<div/>' }
  return createRouter({
    history: createMemoryHistory(),
    routes: routes
      .filter((r) => includeAI || r.path !== '/admin/ai')
      .map((r) =>
        r.redirect && !r.children
          ? r
          : {
              ...r,
              component: placeholder,
              children: r.children?.map((child) => ({ ...child, component: placeholder })),
            },
      ),
  })
}

it.each([
  ['/orders/A', '/orders'],
  ['/manual-orders/A', '/manual-orders'],
  ['/vip/redeem', '/vip/redeem'],
  ['/me/learning', '/me/learning'],
  ['/support/42', '/support'],
  ['/settings/time-nodes', '/settings/time-nodes'],
  ['/dream-wall', '/dream-wall'],
])('详情页 %s 保持所属分区，目录入口可达', (path, parent) => {
  const router = routerForMenu()
  const section = sectionFor(path)
  expect(section.current.to).toBe(parent)
  for (const { to } of section.tabs) {
    const target = router.resolve(to)
    expect(target.matched).toHaveLength(1)
    expect(target.matched[0].redirect).toBeUndefined()
    expect(target.meta.requiresAdmin).toBeFalsy()
  }
})
it('应用首页、管理后台和相似前缀不能误匹配个人分区', () => {
  for (const path of ['/', '/me', '/admin', '/admin/orders', '/messages-old', '/vips', '/login'])
    expect(sectionFor(path)).toBeNull()
})

it('手机个人目录可以展开、关闭并定位到当前订单', async () => {
  const router = routerForMenu()
  await router.push('/orders/A')
  wrapper = mount(SectionNav, {
    attachTo: document.body,
    props: { section: sectionFor('/orders/A') },
    global: { plugins: [router] },
  })
  const toggle = wrapper.get('button')
  expect(toggle.attributes('aria-expanded')).toBe('false')
  await toggle.trigger('click')
  expect(wrapper.get('nav').classes()).toContain('expanded')
  expect(wrapper.get('nav a[aria-current=page]').attributes('href')).toBe('/orders')
  const current = wrapper.get('nav a[aria-current=page]')
  current.element.focus()
  await current.trigger('keydown', { key: 'Escape' })
  expect(document.activeElement).toBe(toggle.element)
  expect(toggle.attributes('aria-expanded')).toBe('false')
  await toggle.trigger('click')
  await wrapper.get('a[href="/activities"]').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/activities')
  expect(toggle.attributes('aria-expanded')).toBe('false')
})

it.each([true, false])('分组管理菜单保留权限边界，AI 路由可用状态 %s', async (enabled) => {
  const router = routerForMenu(enabled)
  await router.push('/admin')
  wrapper = mount(AdminNav, { attachTo: document.body, global: { plugins: [router] } })
  const toggle = wrapper.get('[aria-controls="admin-index"]')
  await toggle.trigger('click')
  expect(toggle.attributes('aria-expanded')).toBe('true')
  const links = wrapper.findAll('nav a').map((a) => a.attributes('href'))
  const available = router
    .getRoutes()
    .filter((r) => r.meta.requiresAdmin && !r.redirect)
    .map((r) => (r.path === '/admin/manual-orders/:orderNo' ? '/admin/manual-orders' : r.path))
  expect(links.sort()).toEqual([...new Set(available)].sort())
  expect(wrapper.get('nav a[aria-current=page]').attributes('href')).toBe('/admin')
  await router.push('/admin/manual-orders/SYN-238')
  expect(router.currentRoute.value.meta.requiresAdmin).toBe(true)
  const orders = wrapper.get('nav a[href="/admin/manual-orders"]')
  expect(wrapper.findAll('nav a[aria-current=page]').map((a) => a.attributes('href'))).toEqual([
    '/admin/manual-orders',
  ])
  orders.element.focus()
  await orders.trigger('keydown', { key: 'Escape' })
  expect(document.activeElement).toBe(toggle.element)
  expect(toggle.attributes('aria-expanded')).toBe('false')
  await toggle.trigger('click')
  await orders.trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/admin/manual-orders')
  expect(toggle.attributes('aria-expanded')).toBe('false')
  await wrapper.get('[aria-label="页面搜索"]').trigger('click')
  expect(wrapper.emitted('search')).toHaveLength(1)
})

it.each(['/rooms', '/mistakes'])(
  '分区切换 %s 时等待账号激活，重新登录与切换记录均不复用旧视图',
  async (path) => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: routes
        .filter((r) => r.children?.some((c) => c.path === path))
        .map((r) => ({
          ...r,
          component: WorkspaceSection,
          children: r.children.map((c) => ({
            ...c,
            component: { template: '<input aria-label="合成草稿" />' },
          })),
        })),
    })
    auth.activatingAccount = true
    await router.push(path + '?id=first')
    wrapper = mount({ template: '<router-view/>' }, { global: { plugins: [router] } })
    expect(wrapper.find('.workspace-content input').exists()).toBe(false)
    expect(wrapper.get('.workspace-content [role=status]').text()).toContain('尚未就绪')
    expect(wrapper.get('.workspace-tabs [aria-current=page]').attributes('href')).toBe(path)
    auth.activatingAccount = false
    await nextTick()
    const field = () => wrapper.get('.workspace-content input')
    await field().setValue('仅旧会话可见')
    auth.sessionGeneration++
    await nextTick()
    expect(field().element.value).toBe('')
    await field().setValue('仅第一条记录可见')
    await router.push(path + '?id=second')
    expect(field().element.value).toBe('')
    await field().setValue('仅原账号可见')
    auth.user.id++
    await nextTick()
    expect(field().element.value).toBe('')
  },
)

it('桌面顶栏支持键盘收起今日目标、打开搜索和从进度卡进入专注', async () => {
  const router = routerForMenu()
  await router.push('/tasks')
  wrapper = mount(DesktopNav, { attachTo: document.body, global: { plugins: [router] } })
  expect(wrapper.get('nav a[aria-current=page]').attributes('href')).toBe('/review')
  const search = wrapper.get('.desktop-search')
  await search.trigger('click')
  expect(wrapper.emitted('search')[0][0]).toBe(search.element)
  const goal = wrapper.get('details')
  await goal.get('summary').trigger('click')
  expect(goal.element.open).toBe(true)
  expect(goal.get('[role=progressbar]').attributes('aria-valuenow')).toBe('50')
  await goal.get('a').trigger('keydown', { key: 'Escape' })
  expect(goal.element.open).toBe(false)
  await goal.get('summary').trigger('click')
  await goal.get('a').trigger('click')
  await flushPromises()
  expect(goal.element.open).toBe(false)
  expect(router.currentRoute.value.path).toBe('/focus')
  expect(wrapper.get('nav a[aria-current=page]').attributes('href')).toBe('/focus')
})

it('移动底栏切换分区后保留计时提示、未读数量和当前分区标记', async () => {
  const router = routerForMenu()
  await router.push('/tasks')
  wrapper = mount(TabBar, { global: { plugins: [router] } })
  expect(wrapper.get('[aria-current=page]').attributes('href')).toBe('/review')
  await wrapper.get('a[href="/companion"]').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/rooms')
  expect(wrapper.get('[aria-current=page]').attributes('href')).toBe('/companion')
  expect(wrapper.get('a[href="/focus"] .run-dot').attributes('aria-label')).toContain('计时')
  const badge = wrapper.get('a[href="/me"] .notification-count')
  expect(badge.text()).toBe('99+')
  expect(badge.attributes('aria-label')).toBe('101 条未读消息')
  await wrapper.get('a[href="/me"]').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/me')
})
