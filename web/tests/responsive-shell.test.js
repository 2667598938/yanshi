// @vitest-environment happy-dom
// 只验证实际组件的媒体规则与导航/编辑交互；像素、触控仍由真实浏览器验收。
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import App from '../src/App.vue'
import WorkspaceSection from '../src/components/WorkspaceSection.vue'
import { routes } from '../src/router'
import TasksView from '../src/views/TasksView.vue'
import { readFileSync } from 'node:fs'
import { parse, compileStyle } from '@vue/compiler-sfc'
const baseCSS = readFileSync('src/assets/styles/main.css', 'utf8')
const responsiveCSS = readFileSync('src/assets/styles/responsive.css', 'utf8')
const taskStyles = parse(readFileSync('src/views/TasksView.vue', 'utf8')).descriptor.styles
const scopedTaskCSS = taskStyles
  .map(
    (style) =>
      compileStyle({ source: style.content, id: TasksView.__scopeId, scoped: style.scoped }).code,
  )
  .join('\n')
vi.mock('../src/composables/useGroupPresence', () => ({ useGroupPresence: vi.fn() }))
vi.mock('../src/composables/useTimerOwnership', () => ({ useTimerOwnership: vi.fn() }))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => ({}) }))
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ user: { id: 1 }, isAdmin: true, isLoggedIn: true }),
}))
vi.mock('../src/stores/notifications', () => ({
  useNotificationsStore: () => ({ unread: 0, start: vi.fn(), stop: vi.fn() }),
}))
vi.mock('../src/stores/subjects', () => ({ useSubjectsStore: () => ({ active: [], byId: {} }) }))
let wrapper, style
afterEach(() => {
  wrapper?.unmount()
  style?.remove()
  window.happyDOM.setViewport({ width: 1024, height: 768 })
})
async function render(width) {
  window.happyDOM.settings.disableComputedStyleRendering = false
  window.happyDOM.setViewport({ width, height: 900 })
  // 模拟路由懒加载：局部 scoped 样式晚于全局样式注入。
  style = document.createElement('style')
  style.textContent = baseCSS + '\n' + responsiveCSS + '\n' + scopedTaskCSS
  document.head.append(style)
  const placeholder = { template: '<div class="page">页面内容</div>' }
  const testRoutes = routes.map((route) =>
    route.children
      ? {
          ...route,
          component: WorkspaceSection,
          children: route.children.map((child) => ({
            ...child,
            component: child.name === 'tasks' ? TasksView : placeholder,
          })),
        }
      : route.redirect
        ? route
        : { ...route, component: placeholder },
  )
  const router = createRouter({ history: createMemoryHistory(), routes: testRoutes })
  await router.push('/tasks')
  await router.isReady()
  wrapper = mount(App, {
    attachTo: document.body,
    global: {
      plugins: [router],
      stubs: {
        SessionIssues: true,
        CommunityIssues: true,
        OfflineBanner: true,
        ToastLayer: true,
        ConflictDialog: true,
      },
    },
  })
  await flushPromises()
  return router
}
it.each([1024, 1366, 1440, 1920])(
  '电脑宽度 %ipx 能通过导航进入二级页，编辑区与列表同时保留',
  async (width) => {
    const router = await render(width)
    expect(getComputedStyle(wrapper.get('.desktop-nav').element).display).not.toBe('none')
    expect(getComputedStyle(wrapper.get('.task-workspace').element).display).toBe('grid')
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('新建任务'))
      .trigger('click')
    expect(wrapper.find('.task-editor-mask').exists()).toBe(true)
    expect(getComputedStyle(wrapper.get('.task-editor-mask').element).position).toBe('sticky')
    expect(wrapper.find('.rate-card').exists()).toBe(true)
    const workspaceHeading = wrapper.get('.workspace-header h1').element
    await wrapper.get('.desktop-nav a[href="/review"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/stats')
    expect(wrapper.get('.app-main').attributes('data-view')).toBe('stats')
    expect(wrapper.get('.workspace-header h1').element).toBe(workspaceHeading)
    expect(wrapper.get('.workspace-tabs a[href="/stats"]').attributes('aria-current')).toBe('page')
  },
)
it('375px 复盘导航保留全部入口，换行不改变键盘顺序与当前页', async () => {
  await render(375)
  const tabs = wrapper.findAll('.workspace-tabs a')
  expect(tabs.map((link) => link.text())).toEqual([
    '学习统计',
    '任务计划',
    '错题本',
    '挖空背诵',
    '真题套卷',
    '二刷重测',
  ])
  expect(tabs.every((link) => link.element.tabIndex === 0)).toBe(true)
  await tabs[2].trigger('click')
  await flushPromises()
  expect(wrapper.get('.workspace-tabs [aria-current="page"]').text()).toBe('错题本')
})

it.each([360, 390, 430])('手机宽度 %ipx 隐藏侧栏，任务编辑仍能打开与取消', async (width) => {
  await render(width)
  expect(getComputedStyle(wrapper.get('.desktop-nav').element).display).toBe('none')
  expect(wrapper.get('.tabbar a[href="/review"]').attributes('aria-current')).toBe('page')
  await wrapper
    .findAll('button')
    .find((b) => b.text().includes('新建任务'))
    .trigger('click')
  expect(wrapper.find('.sheet').exists()).toBe(true)
  expect(getComputedStyle(wrapper.get('.task-editor-mask').element).position).not.toBe('sticky')
  await wrapper
    .findAll('.sheet button')
    .find((b) => b.text() === '取消')
    .trigger('click')
  expect(wrapper.find('.sheet').exists()).toBe(false)
})

it('伴学旧链接保留查询参数，详情保持资料标签选中，返回恢复列表路由', async () => {
  const router = await render(390)
  await router.push('/resources?tab=fav')
  expect(router.currentRoute.value.query.tab).toBe('fav')
  expect(wrapper.get('.workspace-header h1').text()).toBe('伴学与资料')
  expect(wrapper.get('.tabbar a[href="/companion"]').attributes('aria-current')).toBe('page')
  await router.push('/resources/5')
  expect(wrapper.get('.workspace-tabs a[href="/resources"]').attributes('aria-current')).toBe(
    'page',
  )
  expect(wrapper.find('.tabbar').exists()).toBe(false)
  router.back()
  await flushPromises()
  expect(router.currentRoute.value.fullPath).toBe('/resources?tab=fav')
  expect(wrapper.find('.tabbar').exists()).toBe(true)
})
