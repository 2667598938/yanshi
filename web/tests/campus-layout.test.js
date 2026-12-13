// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { afterEach, it, expect, vi } from 'vitest'
import SectionNav from '../src/components/SectionNav.vue'
import AdminNav from '../src/components/AdminNav.vue'
import { sectionFor } from '../src/router/sections'
import { routes } from '../src/router'

vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({}) }))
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
      .map((r) => (r.redirect ? r : { ...r, component: placeholder })),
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
    props: { section: sectionFor('/orders/A') },
    global: { plugins: [router] },
  })
  const toggle = wrapper.get('button')
  expect(toggle.attributes('aria-expanded')).toBe('false')
  await toggle.trigger('click')
  expect(wrapper.get('nav').classes()).toContain('expanded')
  expect(wrapper.get('nav a[aria-current=page]').attributes('href')).toBe('/orders')
  await toggle.trigger('keydown', { key: 'Escape' })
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
  wrapper = mount(AdminNav, { global: { plugins: [router] } })
  const toggle = wrapper.get('[aria-controls="admin-index"]')
  await toggle.trigger('click')
  expect(toggle.attributes('aria-expanded')).toBe('true')
  const links = wrapper.findAll('nav a').map((a) => a.attributes('href'))
  const available = router
    .getRoutes()
    .filter((r) => r.meta.requiresAdmin && !r.redirect)
    .map((r) => r.path)
  expect(links.sort()).toEqual(available.sort())
  await wrapper.get('a[href="/admin/manual-orders"]').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/admin/manual-orders')
  expect(toggle.attributes('aria-expanded')).toBe('false')
  await wrapper.get('[aria-label="页面搜索"]').trigger('click')
  expect(wrapper.emitted('search')).toHaveLength(1)
})
