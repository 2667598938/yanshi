// @vitest-environment happy-dom
import { createRouter, createMemoryHistory } from 'vue-router'
import { expect, it } from 'vitest'
import { routes } from '../src/router'
import { authorizeRoute } from '../src/router/access'

function stubRouter(isLoggedIn) {
  const stub = { template: '<div>页面</div>' }
  const flatten = (list) =>
    list.flatMap((route) => [
      route.redirect ? route : { ...route, component: stub, children: undefined },
      ...(route.children ? flatten(route.children) : []),
    ])
  const router = createRouter({ history: createMemoryHistory(), routes: flatten(routes) })
  router.beforeEach((to) => authorizeRoute(to, { isLoggedIn, isAdmin: false }))
  return router
}

it.each([true, false])('AI 设置页可达且需登录，登录状态 %s', async (isLoggedIn) => {
  const router = stubRouter(isLoggedIn)
  await router.push('/ai/settings')
  expect(router.currentRoute.value.path).toBe(isLoggedIn ? '/ai/settings' : '/login')
  if (!isLoggedIn) expect(router.currentRoute.value.query.redirect).toBe('/ai/settings')
})

it.each(['/group-learning', '/overview'])('%s 有真实路由且需登录', async (path) => {
  const router = stubRouter(true)
  await router.push(path)
  expect(router.currentRoute.value.path).toBe(path)
  const guest = stubRouter(false)
  await guest.push(path)
  expect(guest.currentRoute.value.path).toBe('/login')
})
