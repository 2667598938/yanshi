// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import { activateAccount, activeAccountId, db } from '../src/platform/db'
import { useTimerStore } from '../src/features/study/stores/timer'
import MeView from '../src/features/account/pages/MeView.vue'

const userId = 730
const today = '2026-12-06'
let wrapper

async function openMe() {
  wrapper?.unmount()
  const pinia = createPinia()
  setActivePinia(pinia)
  await useTimerStore(pinia).load()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/me', component: MeView },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push('/me')
  wrapper = mount(RouterView, { global: { plugins: [pinia, router] } })
  await flushPromises()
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

it('个人名片重开后仍按和今日同一口径统计累计完成番茄，并保留历史记录和有效分钟', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(`${today}T12:00:00+08:00`))
  await activateAccount(userId)
  const full = { mode: 'timer', plannedMin: 25, actualSec: 1500, status: 'done', date: today }
  await db.sessions.bulkAdd([
    { ...full, id: 'full' },
    { ...full, id: 'early', actualSec: 600 },
    { ...full, id: 'stopwatch', mode: 'stopwatch', plannedMin: 0, actualSec: 900 },
    { id: 'legacy', mode: 'timer', actualSec: 300, status: 'done', date: today },
    { ...full, id: 'quit', status: 'quit', actualSec: 120 },
    { ...full, id: 'invalid', validation_issue: '时间证据无效' },
    { ...full, id: 'conflict', conflict_flag: true },
    { ...full, id: 'earlier-day', date: '2026-12-05' },
  ])
  const sessionsBefore = await db.sessions.orderBy('id').toArray()
  const outboxBefore = await db.outbox.toArray()

  await openMe()
  expect(readMetric('.rhythm-foot', '今日')).toBe('57分钟')
  expect(readMetric('.rhythm-foot', '今日番茄')).toBe('2颗')
  expect(readMetric('.profile-stats', '累计专注')).toBe('1h 22m')
  const totalCount = readMetric('.profile-stats', '完成番茄')

  await openMe()
  expect(readMetric('.rhythm-foot', '今日')).toBe('57分钟')
  expect(readMetric('.rhythm-foot', '今日番茄')).toBe('2颗')
  expect(readMetric('.profile-stats', '累计专注')).toBe('1h 22m')
  expect(readMetric('.profile-stats', '完成番茄')).toBe(totalCount)
  expect(await db.sessions.orderBy('id').toArray()).toEqual(sessionsBefore)
  expect(await db.outbox.toArray()).toEqual(outboxBefore)
  expect(totalCount).toBe('3 颗')
})
