// @vitest-environment happy-dom
import { createRouter, createMemoryHistory } from 'vue-router'
import { expect, it } from 'vitest'
import { routes } from '../src/app/router'
import { authorizeRoute } from '../src/app/router/access'

it.each([true, false])('旧 AI 设置入口按登录状态转发，登录状态 %s', async (isLoggedIn) => {
  const stub = { template: '<div>页面</div>' }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: routes.map((route) => (route.redirect ? route : { ...route, component: stub })),
  })
  router.beforeEach((to) => authorizeRoute(to, { isLoggedIn, isAdmin: false }))
  await router.push('/ai/settings')
  expect(router.currentRoute.value.path).toBe(isLoggedIn ? '/ai' : '/login')
  if (!isLoggedIn) expect(router.currentRoute.value.query.redirect).toBe('/ai')
})
