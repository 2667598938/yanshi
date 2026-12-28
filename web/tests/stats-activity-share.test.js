// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'
import { activateAccount, activeAccountId, db } from '../src/platform/db'
import { useClockStore } from '../src/shared/stores/clock'
import { useTimerStore } from '../src/features/study/stores/timer'
import StatsView from '../src/features/study/pages/StatsView.vue'

const accountId = 732
const today = '2026-12-06'
const historicalRow = {
  id: 'historical',
  date: '2026-12-05',
  actualSec: 1200,
  activityType: 'retired',
}
let wrapper

async function openStats(rows) {
  await activateAccount(accountId)
  await db.sessions.bulkAdd(rows.map((row) => ({ date: today, status: 'done', ...row })))
  await db.outbox.add({
    recordId: 'historical',
    type: 'session',
    createdAt: '2026-12-05T00:00:00Z',
  })
  const storedSessions = await db.sessions.orderBy('id').toArray()
  const storedOutbox = await db.outbox.toArray()
  const pinia = createPinia()
  setActivePinia(pinia)
  useClockStore(pinia).today = today
  await useTimerStore(pinia).load()

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/stats', component: StatsView },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push('/stats')
  wrapper = mount(StatsView, { global: { plugins: [pinia, router] } })
  return { storedSessions, storedOutbox }
}

function expectActivityShares(labels) {
  expect(wrapper.findAll('.type-legend .tl-item').map((item) => item.text())).toEqual(labels)
  expect(wrapper.findAll('.type-track .type-seg').map((item) => item.attributes('title'))).toEqual(
    labels,
  )
}

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  if (activeAccountId() === accountId) {
    await db.delete()
    await activateAccount(null)
  }
})

it('学习类型占比合并缺类型和历史失配时长，保留有效分母及本地数据', async () => {
  const { storedSessions, storedOutbox } = await openStats([
    { id: 'practice', actualSec: 900, activityType: 'practice' },
    historicalRow,
    { id: 'untagged', actualSec: 600 },
    { id: 'conflict', actualSec: 1200, activityType: 'practice', conflict_flag: true },
    { id: 'invalid', actualSec: 1800, activityType: 'retired', validation_issue: '时间证据无效' },
  ])

  expect(useTimerStore().totalMin).toBe(45)
  expect(useTimerStore().todayMin).toBe(25)
  expectActivityShares(['未标注 67%', '刷题 33%'])
  expect(await db.sessions.orderBy('id').toArray()).toEqual(storedSessions)
  expect(await db.outbox.toArray()).toEqual(storedOutbox)
})

it('仅有历史失配记录时仍显示未标注 100%', async () => {
  await openStats([historicalRow])

  expect(useTimerStore().totalMin).toBe(20)
  expectActivityShares(['未标注 100%'])
})

it('学习类型占比在按秒求和后才取整百分比', async () => {
  await openStats([
    { id: 'practice', actualSec: 60, activityType: 'practice' },
    { id: 'listen', actualSec: 20, activityType: 'listen' },
    { id: 'unknown', actualSec: 20, activityType: 'retired' },
  ])

  expect(useTimerStore().effectiveSessions.reduce((total, row) => total + row.actualSec, 0)).toBe(
    100,
  )
  expectActivityShares(['刷题 60%', '听课 20%', '未标注 20%'])
})

it.each([20, 30])('仅有 %i 秒未标注时仍显示 100%', async (actualSec) => {
  await openStats([{ id: 'untagged', actualSec }])

  expectActivityShares(['未标注 100%'])
})
