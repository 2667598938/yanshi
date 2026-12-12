// @vitest-environment happy-dom
import { createRouter, createMemoryHistory } from 'vue-router'
import { it, expect } from 'vitest'
import { routes } from '../src/router'
import { authorizeRoute, PUBLIC_PAGES } from '../src/router/access'
const stub = { template: '<div>页面</div>' }
function routerFor(auth) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: routes.map((route) => (route.redirect ? route : { ...route, component: stub })),
  })
  router.beforeEach((to) => authorizeRoute(to, auth))
  return router
}
const privateRoutes = routes
  .flatMap((route) => route.children || [route])
  .filter((route) => route.name !== 'not-found' && !PUBLIC_PAGES.has(route.path) && !route.redirect)
it.each(privateRoutes.map((route) => [route.path]))(
  '未登录直接输入 %s 也必须回登录页',
  async (path) => {
    const router = routerFor({ isLoggedIn: false, isAdmin: false })
    const target = path
      .replace(':id', '1')
      .replace(':category(learning|content|account|group|data)', 'learning')
    await router.push(target)
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.redirect).toBe(target)
  },
)
it.each(['/login', '/disclaimer', '/guest/tasks'])('公共页面 %s 可在未登录时访问', async (path) => {
  const router = routerFor({ isLoggedIn: false })
  await router.push(path)
  expect(router.currentRoute.value.path).toBe(path)
})

it('正常账号访问游客任务入口时进入自己的任务页', async () => {
  const router = routerFor({
    isLoggedIn: true,
    isAdmin: false,
    user: { id: 3, onboarding_state: 'done' },
  })
  await router.push('/guest/tasks')
  expect(router.currentRoute.value.path).toBe('/tasks')
})
it('已登录账号可进入学习页，普通成员仍不能进入管理页', async () => {
  const router = routerFor({ isLoggedIn: true, isAdmin: false })
  await router.push('/tasks')
  expect(router.currentRoute.value.path).toBe('/tasks')
  await router.push('/admin')
  expect(router.currentRoute.value.path).toBe('/me')
})
it('未登录保留完整目标与查询参数，不进入游客首页', async () => {
  const router = routerFor({ isLoggedIn: false })
  await router.push('/stats?view=month')
  expect(router.currentRoute.value.query.redirect).toBe('/stats?view=month')
})

it('未登录访问伴学工作区时，保留转发到的业务目标和参数', async () => {
  const router = routerFor({ isLoggedIn: false, isAdmin: false })
  await router.push('/companion?source=share')
  expect(router.currentRoute.value.path).toBe('/login')
  expect(router.currentRoute.value.query.redirect).toBe('/rooms?source=share')
})
it('新用户首次进入先走新手引导，再进首页；引导页本身不重定向', async () => {
  const newUser = {
    isLoggedIn: true,
    isAdmin: false,
    user: { id: 1, target_school: '', exam_date: '', onboarding_state: '' },
  }
  const router = routerFor(newUser)
  await router.push('/')
  expect(router.currentRoute.value.path).toBe('/onboarding')
  await router.push('/tasks')
  expect(router.currentRoute.value.path).toBe('/onboarding')
  await router.push('/onboarding')
  expect(router.currentRoute.value.path).toBe('/onboarding')
})
it('已有数据的老用户与已跳过/已完成的不强制走引导', async () => {
  const oldUser = {
    isLoggedIn: true,
    isAdmin: false,
    user: { id: 2, target_school: 'fudan', exam_date: '2027-12-25', onboarding_state: '' },
  }
  const oldRouter = routerFor(oldUser)
  await oldRouter.push('/')
  expect(oldRouter.currentRoute.value.path).toBe('/')
  const skipped = {
    isLoggedIn: true,
    isAdmin: false,
    user: { id: 3, target_school: '', exam_date: '', onboarding_state: 'skipped' },
  }
  const skippedRouter = routerFor(skipped)
  await skippedRouter.push('/')
  expect(skippedRouter.currentRoute.value.path).toBe('/')
  const done = {
    isLoggedIn: true,
    isAdmin: false,
    user: { id: 4, target_school: '', exam_date: '', onboarding_state: 'done' },
  }
  const doneRouter = routerFor(done)
  await doneRouter.push('/')
  expect(doneRouter.currentRoute.value.path).toBe('/')
})

it.each([false, true])('只有未匹配的地址进入缺页视图，登录状态 %s', async (loggedIn) => {
  const router = routerFor({ isLoggedIn: loggedIn, isAdmin: false })
  await router.push('/missing-synthetic-page?source=fixture')
  expect(router.currentRoute.value.name).toBe('not-found')
  expect(router.currentRoute.value.fullPath).toBe('/missing-synthetic-page?source=fixture')
  await router.push('/admin')
  expect(router.currentRoute.value.path).toBe(loggedIn ? '/me' : '/login')
})
