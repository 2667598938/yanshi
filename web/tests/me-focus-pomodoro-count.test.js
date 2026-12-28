// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, activeAccountId, db } from '../src/platform/db'
import { useTimerStore } from '../src/features/study/stores/timer'
import MeView from '../src/features/account/pages/MeView.vue'

const userId = 728
const today = '2026-12-06'
let wrapper

function readMetric(label) {
  const metric = wrapper
    .findAll('.rhythm-foot .mini-metric')
    .find((item) => item.get('span').text() === label)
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
})

it('我的页今日番茄排除明确提前结束的倒计时和正向计时，仍保留有效专注分钟', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(`${today}T12:00:00+08:00`))
  await activateAccount(userId)
  const rows = [
    { id: 'full', mode: 'timer', plannedMin: 25, actualSec: 1500, status: 'done', date: today },
    { id: 'early', mode: 'timer', plannedMin: 25, actualSec: 600, status: 'done', date: today },
    {
      id: 'stopwatch',
      mode: 'stopwatch',
      plannedMin: 0,
      actualSec: 900,
      status: 'done',
      date: today,
    },
    { id: 'legacy', mode: 'timer', actualSec: 300, status: 'done', date: today },
    { id: 'quit', mode: 'timer', plannedMin: 25, actualSec: 120, status: 'quit', date: today },
    {
      id: 'invalid',
      mode: 'timer',
      plannedMin: 25,
      actualSec: 1500,
      status: 'done',
      validation_issue: '时间证据无效',
      date: today,
    },
    {
      id: 'earlier-day',
      mode: 'timer',
      plannedMin: 25,
      actualSec: 1500,
      status: 'done',
      date: '2026-12-05',
    },
  ]
  await db.sessions.bulkAdd(rows)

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
  wrapper = mount(MeView, { global: { plugins: [pinia, router], stubs: { ProfileCard: true } } })

  expect(readMetric('今日')).toBe('57分钟')
  expect(readMetric('今日番茄')).toBe('2颗')
  expect(await db.sessions.orderBy('id').toArray()).toEqual(
    [...rows].sort((a, b) => a.id.localeCompare(b.id)),
  )
  expect(await db.outbox.count()).toBe(0)
})
