// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import { activateAccount, activeAccountId, db } from '../src/platform/db'
import { useTimerStore } from '../src/features/study/stores/timer'
import HomeView from '../src/features/study/pages/HomeView.vue'
import MeView from '../src/features/account/pages/MeView.vue'

const userId = 729
const today = '2026-12-06'
let wrapper

async function openRoute(path) {
  wrapper?.unmount()
  const pinia = createPinia()
  setActivePinia(pinia)
  await useTimerStore(pinia).load()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: HomeView },
      { path: '/me', component: MeView },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(RouterView, {
    global: {
      plugins: [pinia, router],
      stubs: { SchoolHero: true, ProfileCard: true, TimeNodesHome: true },
    },
  })
  await flushPromises()
  return router
}

function readMetric(container, label) {
  const metric = wrapper
    .get(container)
    .findAll('div')
    .find((item) => item.find('span').exists() && item.get('span').text() === label)
  expect(metric).toBeDefined()
  return metric.get('strong').text()
}

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  if (activeAccountId() === userId) {
    await db.delete()
    await activateAccount(null)
  }
  vi.useRealTimers()
})

it('首页和我的页排除明确提前结束与正向计时，重载后仍显示同样的番茄数与有效分钟', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(`${today}T12:00:00+08:00`))
  await activateAccount(userId)
  const full = { mode: 'timer', plannedMin: 25, actualSec: 1500, status: 'done', date: today }
  const rows = [
    { ...full, id: 'full' },
    { ...full, id: 'early', actualSec: 600 },
    { ...full, id: 'stopwatch', mode: 'stopwatch', plannedMin: 0, actualSec: 900 },
    { id: 'legacy', mode: 'timer', actualSec: 300, status: 'done', date: today },
    { ...full, id: 'quit', status: 'quit', actualSec: 120 },
    { ...full, id: 'invalid', validation_issue: '时间证据无效' },
    { ...full, id: 'conflict', conflict_flag: true },
    { ...full, id: 'earlier-day', date: '2026-12-05' },
  ]
  await db.sessions.bulkAdd(rows)
  const sessionsBefore = await db.sessions.orderBy('id').toArray()
  const outboxBefore = await db.outbox.toArray()
  const router = await openRoute('/')

  expect(readMetric('.today-overview', '今日分钟')).toBe('57')
  const homeCount = readMetric('.today-overview', '专注颗数')

  await router.push('/me')
  await flushPromises()
  expect(readMetric('.rhythm-foot', '今日')).toBe('57分钟')
  expect(readMetric('.rhythm-foot', '今日番茄')).toBe('2颗')

  await openRoute('/me')
  expect(readMetric('.rhythm-foot', '今日')).toBe('57分钟')
  expect(readMetric('.rhythm-foot', '今日番茄')).toBe('2颗')
  await openRoute('/')
  expect(readMetric('.today-overview', '今日分钟')).toBe('57')
  expect(readMetric('.today-overview', '专注颗数')).toBe(homeCount)

  expect(await db.sessions.orderBy('id').toArray()).toEqual(sessionsBefore)
  expect(await db.outbox.toArray()).toEqual(outboxBefore)
  expect(homeCount).toBe('2')
})
